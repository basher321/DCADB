#!/usr/bin/env python3
"""Monthly restore test, run by the owner on this PC (specs/backend/11_go_live.md contract 6; runbook
part G). Creates the empty database dcenter_restore_check in cPanel (refuses if it exists), gives the
migrator role access, and runs deploy/backup/restore_check.py on the server, which restores the newest
production backup into it and prints row counts next to production's. The database is left in place;
remove it by hand in cPanel -> PostgreSQL Databases when done."""
import base64
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from cpanel import CPanel  # noqa: E402

CHECK_DB = "dcenter_restore_check"
APP_ROOT = "dcab_api"


def main() -> int:
    c = CPanel()
    names = {d.get("database") for d in (c.uapi("Postgresql", "list_databases") or [])}
    if CHECK_DB in names:
        print(f"refused: {CHECK_DB} already exists. Remove it by hand first (cPanel -> PostgreSQL Databases).")
        return 2
    print(f"creating the empty database {CHECK_DB}")
    c.uapi("Postgresql", "create_database", name=CHECK_DB)
    migrator = c.env["PG_MIGRATOR_USER"]
    print(f"giving {migrator} access to it")
    c.uapi("Postgresql", "grant_all_privileges", user=migrator, database=CHECK_DB)
    print("uploading and running the restore check on the server")
    c.mkdir(f"{c.home}/{APP_ROOT}/deploy_tools")
    c.write(f"{c.home}/{APP_ROOT}/deploy_tools", "restore_check.py",
            (ROOT / "deploy" / "backup" / "restore_check.py").read_text(encoding="utf-8"))
    r = c.selector("run-script", {"interpreter": "python", "app-root": APP_ROOT,
                                  "script-name": "deploy_tools/restore_check.py", "additional-params": ""})
    text = base64.b64decode(r.get("data", "")).decode("utf-8", "replace")
    m = re.search(r"returncode:\s*(-?\d+)\s*\nstdout:\n(.*?)\nstderr:\n(.*)", text, re.S)
    if not m:
        print(text)
        return 1
    print(m.group(2).rstrip())
    if m.group(3).strip():
        print(m.group(3).strip(), file=sys.stderr)
    print(f"\n{CHECK_DB} is left for you to inspect; remove it by hand when done (runbook part G).")
    return int(m.group(1))


if __name__ == "__main__":
    sys.exit(main())
