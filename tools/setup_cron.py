"""Add the DCAB cron jobs to the cPanel account if they are not there yet (idempotent).

usage: python tools/setup_cron.py [--list]
Jobs: send queued emails every 5 minutes (api/jobs/send_mail.py).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from cpanel import CPanel

JOBS = [
    # (minute, hour, day, month, weekday, script under ~/dcab_api)
    ("*/5", "*", "*", "*", "*", "jobs/send_mail.py"),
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
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
