"""Add the DCAB cron jobs to the cPanel account if they are not there yet (idempotent).

usage: python tools/setup_cron.py [--list]
Jobs: send queued emails every 5 minutes (api/jobs/send_mail.py); keep the website and API apps
awake every 2 minutes (the host stops an idle app, and the next visitor then waits for it to start);
BE-14 upload-folder guard every 5 minutes (puts ~/dcab_files back if it is moved, renamed or deleted).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from cpanel import CPanel, ROOT

JOBS = [
    # (minute, hour, day, month, weekday, script under ~/dcab_api)
    ("*/5", "*", "*", "*", "*", "jobs/send_mail.py"),
]
# Plain commands, no Python start: (minute, hour, day, month, weekday, marker, command)
COMMANDS = [
    ("*/2", "*", "*", "*", "*", "dcab-keep-warm",
     "curl -s -o /dev/null --max-time 25 https://api.dcaban.org/api/health/db; "
     "curl -s -o /dev/null --max-time 25 https://dcaban.org/ # dcab-keep-warm"),
]


def main(argv):
    c = CPanel()
    py = f"{c.home}/virtualenv/dcab_api/3.12/bin/python"
    lines = c.api2("Cron", "listcron")
    data = lines.get("cpanelresult", {}).get("data", []) if isinstance(lines, dict) else []
    existing = [d.get("command", "") for d in data if isinstance(d, dict)]
    if "--list" in argv:
        for d in data:
            if isinstance(d, dict) and d.get("command"):
                print(d.get("minute"), d.get("hour"), d.get("day"), d.get("month"), d.get("weekday"), d["command"])
        return 0
    for minute, hour, day, month, weekday, script in JOBS:
        cmd = f"cd {c.home}/dcab_api && {py} {c.home}/dcab_api/{script} >/dev/null 2>&1"
        if any(script in e for e in existing):
            print(f"already scheduled: {script}")
            continue
        r = c.api2("Cron", "add_line", command=cmd, minute=minute, hour=hour, day=day, month=month, weekday=weekday)
        ok = r.get("cpanelresult", {}).get("data", [{}])[0].get("status") if isinstance(r, dict) else None
        print(f"scheduled {script}: {'ok' if ok else r}")
    # BE-14: the upload-folder guard (deploy/guard/dcab_files_guard.py), refreshed on every run.
    guard = (ROOT / "deploy" / "guard" / "dcab_files_guard.py").read_text(encoding="utf-8")
    c.mkdir(f"{c.home}/dcab_backup")
    c.write(f"{c.home}/dcab_backup", "dcab_files_guard.py", guard)
    print("uploaded ~/dcab_backup/dcab_files_guard.py")
    guard_cmd = (f"{py} {c.home}/dcab_backup/dcab_files_guard.py >/dev/null 2>&1 "
                 "|| echo 'dcab_files_guard repaired the upload folder, see ~/dcab_backup/guard.log' "
                 "# dcab-files-guard")
    if any("dcab-files-guard" in e for e in existing):
        print("already scheduled: dcab-files-guard")
    else:
        r = c.api2("Cron", "add_line", command=guard_cmd, minute="*/5", hour="*", day="*", month="*", weekday="*")
        ok = r.get("cpanelresult", {}).get("data", [{}])[0].get("status") if isinstance(r, dict) else None
        print(f"scheduled dcab-files-guard: {'ok' if ok else r}")
    for minute, hour, day, month, weekday, marker, cmd in COMMANDS:
        if any(marker in e for e in existing):
            print(f"already scheduled: {marker}")
            continue
        r = c.api2("Cron", "add_line", command=cmd, minute=minute, hour=hour, day=day, month=month, weekday=weekday)
        ok = r.get("cpanelresult", {}).get("data", [{}])[0].get("status") if isinstance(r, dict) else None
        print(f"scheduled {marker}: {'ok' if ok else r}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
