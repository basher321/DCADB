#!/usr/bin/env python3
"""DCAB production backup (specs/backend/11_go_live.md contract 5; plan section 4). Runs ON THE SERVER,
from cron at 03:15 Dhaka (deploy/cron) or by deploy/release.py before a release.

- Reads ~/.dcab_db.json (mode 600) without printing it; dumps the production database only, as the
  migrator role; refuses any other database name.
- pg_dump -Fc to ~/dcab_backups/prod/db/dcenter_dcab_YYYYMMDD_HHMM.dump (via a .part file), checked
  with pg_restore --list before it gets its final name.
- Files: ~/dcab_files/live copied to ~/dcab_backups/prod/files/YYYYMMDD/, hard-linking files that
  are unchanged since the newest earlier copy (rsync is not installed on this host).
- Rotation (the only deleting in the project), only after both steps succeed, only in those two
  folders and only names matching this script's own patterns: keep the newest 14 and the newest 8
  Sunday copies; nothing is deleted while fewer than 3 copies exist.
- Exit code 1 on any failure (cron reports it); a failure never rotates.
- --no-rotate (Settings > Backup, specs/backend/22_manual_backup.md): dump and files only, no rotation.
"""
import datetime
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

PROD_DB = "dcenter_dcab"
HOME = pathlib.Path(os.path.expanduser("~"))
BASE = HOME / "dcab_backups" / "prod"
DB_DIR, FILES_DIR = BASE / "db", BASE / "files"
SOURCE_FILES = HOME / "dcab_files" / "live"
DUMP_RE = re.compile(r"^dcenter_dcab_(\d{8})_\d{4}\.dump$")
DAY_RE = re.compile(r"^(\d{8})$")
KEEP_DAILY, KEEP_SUNDAYS, MIN_COPIES = 14, 8, 3


def say(msg: str) -> None:
    print(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def fail(msg: str) -> None:
    say(f"FAILED: {msg}")
    sys.exit(1)


def config():
    conf = json.loads((HOME / ".dcab_db.json").read_text())
    if conf["databases"]["live"] != PROD_DB:
        fail(f"the live database in ~/.dcab_db.json is not {PROD_DB}; refusing")
    return conf["roles"]["migrator"]


def dump(role) -> pathlib.Path:
    DB_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(BASE, 0o700)
    dumps = sorted(p for p in DB_DIR.iterdir() if DUMP_RE.match(p.name))
    need = 2 * (dumps[-1].stat().st_size if dumps else 50_000_000)
    if shutil.disk_usage(DB_DIR).free < need:
        fail(f"not enough free space ({need} bytes needed); old copies kept")
    name = f"{PROD_DB}_{datetime.datetime.now():%Y%m%d_%H%M}.dump"
    final, part = DB_DIR / name, DB_DIR / (name + ".part")
    env = dict(os.environ, PGPASSWORD=role["password"])
    say(f"dumping {PROD_DB} to {final}")
    p = subprocess.run(["pg_dump", "-h", "localhost", "-U", role["user"], "-Fc", "-f", str(part), PROD_DB],
                       env=env, capture_output=True, text=True)
    if p.returncode != 0:
        part.unlink(missing_ok=True)
        fail(f"pg_dump: {p.stderr.strip()[:300]}")
    os.chmod(part, 0o600)
    say("checking the dump with pg_restore --list")
    p = subprocess.run(["pg_restore", "--list", str(part)], capture_output=True, text=True)
    if p.returncode != 0 or "TABLE DATA" not in p.stdout:
        part.unlink(missing_ok=True)
        fail(f"pg_restore --list: {p.stderr.strip()[:300] or 'no table data in the dump'}")
    part.rename(final)
    say(f"dump ok: {final.name} ({final.stat().st_size} bytes)")
    return final


def copy_files() -> pathlib.Path:
    FILES_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    today = f"{datetime.date.today():%Y%m%d}"
    dest = FILES_DIR / today
    earlier = sorted(p for p in FILES_DIR.iterdir() if DAY_RE.match(p.name) and p.name != today and p.is_dir())
    prev = earlier[-1] if earlier else None
    tmp = FILES_DIR / (today + ".part")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    say(f"copying {SOURCE_FILES} to {dest}" + (f" (unchanged files linked to {prev.name})" if prev else ""))
    linked = copied = 0
    if SOURCE_FILES.is_dir():
        for src in SOURCE_FILES.rglob("*"):
            if src.is_symlink():
                continue
            rel = src.relative_to(SOURCE_FILES)
            out = tmp / rel
            if src.is_dir():
                out.mkdir(parents=True, exist_ok=True)
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            old = prev / rel if prev else None
            st = src.stat()
            if old is not None and old.is_file() and not old.is_symlink():
                o = old.stat()
                if o.st_size == st.st_size and int(o.st_mtime) == int(st.st_mtime):
                    os.link(old, out)
                    linked += 1
                    continue
            shutil.copy2(src, out)
            copied += 1
    if dest.exists():
        shutil.rmtree(dest)
    tmp.rename(dest)
    os.chmod(dest, 0o700)
    say(f"files ok: {copied} copied, {linked} linked")
    return dest


def sunday(day: str) -> bool:
    return datetime.datetime.strptime(day, "%Y%m%d").weekday() == 6


def rotate(folder: pathlib.Path, pattern: re.Pattern) -> None:
    items = sorted((p for p in folder.iterdir() if pattern.match(p.name) and not p.is_symlink()),
                   key=lambda p: p.name, reverse=True)
    if len(items) < MIN_COPIES:
        say(f"rotation skipped in {folder.name}: only {len(items)} copies")
        return
    keep = set(items[:KEEP_DAILY])
    keep |= set([p for p in items if sunday(pattern.match(p.name).group(1))][:KEEP_SUNDAYS])
    for p in items:
        if p in keep:
            continue
        say(f"deleting old copy {folder.name}/{p.name}")
        if p.is_dir():
            shutil.rmtree(p)
        else:
            p.unlink()


def main() -> None:
    role = config()
    dump(role)
    copy_files()
    if "--no-rotate" in sys.argv[1:]:  # Settings > Backup (manual run): old copies are left to the daily run
        say("rotation skipped (manual backup)")
    else:
        rotate(DB_DIR, DUMP_RE)
        rotate(FILES_DIR, DAY_RE)
    say("backup finished")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # never print secrets: only the error class and a short message
        fail(f"{type(e).__name__}: {str(e)[:300]}")
