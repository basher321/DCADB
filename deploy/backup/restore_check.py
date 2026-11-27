#!/usr/bin/env python3
"""Server side of the monthly restore test (specs/backend/11_go_live.md contract 6). Started by
deploy/restore_test.py after it created the empty database dcenter_restore_check in cPanel.

Restores the newest production dump into dcenter_restore_check (refuses if that database already has
tables), then prints row counts of the main tables next to the production counts. The database is
left for the owner to look at; the runbook (part G) says how to remove it by hand."""
import json
import os
import pathlib
import re
import subprocess
import sys

import psycopg

HOME = pathlib.Path(os.path.expanduser("~"))
CHECK_DB, PROD_DB = "dcenter_restore_check", "dcenter_dcab"
DB_DIR = HOME / "dcab_backups" / "prod" / "db"
TABLES = ("users", "members", "membership_applications", "membership_periods", "invoices", "payments", "receipts",
          "refunds", "events", "event_registrations", "training_enrolments", "certificates", "notifications",
          "outbound_messages", "contact_messages", "audit_logs", "posts", "media_assets", "site_settings",
          "integration_settings", "assistant_answers")


def connect(role, db):
    return psycopg.connect(dbname=db, user=role["user"], password=role["password"], host="localhost", autocommit=True)


def counts(conn):
    out = {}
    for t in TABLES:
        try:
            out[t] = conn.execute(f"SELECT count(*) FROM dcab.{t}").fetchone()[0]
        except psycopg.Error:
            out[t] = None
    return out


def main():
    conf = json.loads((HOME / ".dcab_db.json").read_text())
    role = conf["roles"]["migrator"]
    dumps = sorted(p for p in DB_DIR.glob("dcenter_dcab_*.dump") if re.match(r"^dcenter_dcab_\d{8}_\d{4}\.dump$", p.name))
    if not dumps:
        sys.exit("no backup found in ~/dcab_backups/prod/db")
    newest = dumps[-1]
    with connect(role, CHECK_DB) as c:
        n = c.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema NOT IN "
                      "('pg_catalog', 'information_schema')").fetchone()[0]
        if n:
            sys.exit(f"{CHECK_DB} is not empty ({n} tables); remove it by hand first (runbook part G)")
    print(f"restoring {newest.name} into {CHECK_DB}", flush=True)
    p = subprocess.run(["pg_restore", "-h", "localhost", "-U", role["user"], "--no-owner", "--no-privileges",
                        "-d", CHECK_DB, str(newest)], env=dict(os.environ, PGPASSWORD=role["password"]),
                       capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stderr.strip()[:2000])
        sys.exit("pg_restore reported errors (above)")
    with connect(role, CHECK_DB) as c:
        restored = counts(c)
    with connect(role, PROD_DB) as c:
        live = counts(c)
    print(f"{'table':28s} {'restored':>10s} {'production':>11s}")
    same = True
    for t in TABLES:
        mark = "" if restored[t] == live[t] else "   (differs: changes since the backup?)"
        same = same and not mark
        print(f"{t:28s} {str(restored[t]):>10s} {str(live[t]):>11s}{mark}")
    print("restore test: counts match" if same else "restore test: some counts differ (see above)")


if __name__ == "__main__":
    main()
