"""Settings > Backup (specs/backend/22_manual_backup.md): an admin or super admin makes a backup now.

Runs the server's backup script (deploy/backup/dcab_backup.py, installed as ~/dcab_backup/dcab_backup.py)
with --no-rotate: the live database is dumped and checked, the uploaded files are copied, nothing is
deleted. The API itself never reads the database credentials the script uses and never prints the
script's output (the script never prints secrets; only its result lines are parsed).
Live site only; one backup at a time.
"""
import os
import pathlib
import re
import subprocess
import sys

from sqlalchemy.orm import Session

from ..core.config import is_production
from ..core.errors import AppError
from .audit import write_audit

HOME = pathlib.Path(os.path.expanduser("~"))
TIMEOUT_S = 600
DUMP_LINE = re.compile(r"dumping \S+ to (\S+\.dump)")
DUMP_OK = re.compile(r"dump ok: \S+ \((\d+) bytes\)")
FILES_LINE = re.compile(r"copying \S+ to (\S+)")
FILES_OK = re.compile(r"files ok: (\d+) copied, (\d+) linked")
FAILED = re.compile(r"FAILED: (.*)")


def script() -> pathlib.Path:
    return pathlib.Path(os.environ.get("DCAB_BACKUP_SCRIPT") or HOME / "dcab_backup" / "dcab_backup.py")


def _run() -> str:
    """Run the script; returns its output. Separate so tests can replace it."""
    p = subprocess.run([sys.executable, str(script()), "--no-rotate"], capture_output=True, text=True,
                       timeout=TIMEOUT_S, cwd=str(HOME))
    out = (p.stdout or "") + (p.stderr or "")
    if p.returncode != 0:
        m = FAILED.search(out)
        reason = m.group(1)[:200] if m else "the backup script stopped with an error"
        raise AppError("backup_failed", f"The backup failed: {reason}. Nothing was deleted.", 500)
    return out


def parse(out: str) -> dict:
    dump, size, files, counts = DUMP_LINE.search(out), DUMP_OK.search(out), FILES_LINE.search(out), FILES_OK.search(out)
    if not (dump and size and files and counts):
        raise AppError("backup_failed", "The backup finished but its result could not be read. "
                                        "Please check ~/dcab_backup in cPanel File Manager.", 500)
    return {"database_file": dump.group(1), "database_bytes": int(size.group(1)),
            "files_folder": files.group(1), "files_copied": int(counts.group(1)) + int(counts.group(2))}


def make_backup(db: Session, *, actor, ip) -> dict:
    if not is_production():
        raise AppError("backup_live_only", "Backups are made on the live site only.", 409)
    if not script().is_file():
        raise AppError("backup_not_installed", "The backup script is not installed on this server.", 503)
    import fcntl  # Linux only (the server); imported here so the app still loads on Windows

    lock_path = HOME / "dcab_backups" / ".manual_backup.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(lock_path, "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise AppError("backup_running", "A backup is already running. Please wait a minute.", 409) from None
        try:
            result = parse(_run())
        except subprocess.TimeoutExpired:
            raise AppError("backup_failed", "The backup took too long and was stopped. Nothing was deleted.",
                           500) from None
    write_audit(db, "backup.created", "Backup made from Settings", actor.id, actor.role, ip,
                details=result, entity_type="backup", entity_id=None)
    db.commit()
    return result
