#!/usr/bin/env python3
"""DCAB upload-folder guard (specs/backend/14_files_guard.md). Runs ON THE SERVER from cron every 5 minutes.

The API refuses to start when its STORAGE_ROOT (~/dcab_files/live, staging: ~/dcab_files/staging) is
missing. On 2026-11-28 the folder was moved into ~/dcab_backup by hand and the API was down until it
was moved back. This guard repairs that without anyone:

1. Nothing to do (both folders exist): exit 0 and write nothing.
2. A folder is missing: look in the home folder (3 levels deep) for a moved or renamed copy - any
   folder holding live/ (or staging/) with private/ and public/ inside - and move it back (a rename;
   nothing is copied or deleted).
3. Not found anywhere (deleted): live is copied back from the newest nightly backup
   (~/dcab_backups/prod/files/YYYYMMDD); staging, which has no backup, gets empty private/ and public/.
4. Restart the API app(s) concerned (Passenger: touch <app>/tmp/restart.txt).
Every repair is written to ~/dcab_backup/guard.log and the exit code is 1, so cron mails it.
This script never deletes anything.
"""
import datetime
import os
import pathlib
import shutil
import sys

HOME = pathlib.Path(os.environ.get("HOME") or os.path.expanduser("~"))
FILES = HOME / "dcab_files"
TARGETS = {"live": "dcab_api", "staging": "dcab_api_staging"}  # folder -> app that uses it
BACKUP_FILES = HOME / "dcab_backups" / "prod" / "files"
LOG = HOME / "dcab_backup" / "guard.log"
SKIP = {"virtualenv", "nodevenv", "mail", "etc", "logs", "tmp", "ssl", "node_modules", ".cpanel",
        ".trash", "dcab_backups", "dcab_api", "dcab_api_staging", "dcab_web", "dcab_web_staging"}


def say(msg: str) -> None:
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def moved_copies(name: str) -> list[pathlib.Path]:
    """Folders <somewhere>/<any name>/<name> holding private/ and public/ under HOME (max 3 levels), not the
    real one: finds the folder whether it was moved or renamed."""
    found, stack = [], [(HOME, 0)]
    while stack:
        d, depth = stack.pop()
        try:
            entries = [e for e in d.iterdir() if e.is_dir() and not e.is_symlink()]
        except OSError:
            continue
        for e in entries:
            if e != FILES and (e / name / "private").is_dir() and (e / name / "public").is_dir():
                found.append(e / name)
            elif depth < 3 and e.name not in SKIP and not (d == HOME and e.name.startswith(".")):
                stack.append((e, depth + 1))
    return found


def restart(app: str) -> None:
    tmp = HOME / app / "tmp"
    if (HOME / app).is_dir():
        tmp.mkdir(exist_ok=True)
        (tmp / "restart.txt").touch()
        say(f"restarted {app}")


def repair(name: str) -> bool:
    target = FILES / name
    if target.is_dir():
        return False
    FILES.mkdir(mode=0o700, exist_ok=True)
    copies = moved_copies(name)
    if len(copies) == 1:
        src_parent = copies[0].parent
        os.rename(copies[0], target)
        say(f"{target} was missing; moved it back from {copies[0]}")
        try:
            src_parent.rmdir()  # only if now empty; never removes files
        except OSError:
            pass
    elif len(copies) > 1:
        say(f"{target} is missing and several copies exist ({', '.join(map(str, copies))}); "
            "not choosing one - move the right one back by hand")
        return True
    elif name == "live" and BACKUP_FILES.is_dir() and any(p.is_dir() for p in BACKUP_FILES.iterdir()):
        newest = max((p for p in BACKUP_FILES.iterdir() if p.is_dir() and p.name.isdigit()), key=lambda p: p.name)
        shutil.copytree(newest, target)
        say(f"{target} was missing and no moved copy was found; restored from backup {newest}")
    else:
        for sub in ("private", "public"):
            (target / sub).mkdir(parents=True, exist_ok=True)
        say(f"{target} was missing and no copy or backup was found; created it empty")
    os.chmod(target, 0o700)
    restart(TARGETS[name])
    return True


def main() -> int:
    acted = False
    for name in TARGETS:
        try:
            acted = repair(name) or acted
        except Exception as e:  # report and go on with the other folder
            say(f"FAILED repairing {FILES / name}: {e}")
            acted = True
    return 1 if acted else 0


if __name__ == "__main__":
    sys.exit(main())
