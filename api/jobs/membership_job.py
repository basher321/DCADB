"""Run a BE-05 daily membership job through the cPanel runner (this host has no terminal).

usage: membership_job.py <expire-members|queue-renewal-reminders|cancel-stale-payments|reconcile-payments|
                          cancel-unpaid-registrations>
       [--date YYYY-MM-DD] [--staging]

Without --staging the live settings from ~/.dcab_api.env are used. With --staging the job runs
against dcenter_staging with the app role from ~/.dcab_db.json (values never printed).
"""
import json
import os
import pathlib
import sys

args = sys.argv[1:]
if "--staging" in args:
    args.remove("--staging")
    conf = json.loads(pathlib.Path(os.path.expanduser("~/.dcab_db.json")).read_text())
    os.environ.update({"PG_DB": conf["databases"]["staging"], "PG_USER": conf["roles"]["app"]["user"],
                       "PG_PASS": conf["roles"]["app"]["password"], "PG_HOST": "localhost",
                       "DCAB_EXPECTED_DB": conf["databases"]["staging"], "DCAB_APP_ROLE": conf["roles"]["app"]["user"]})
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    import jobenv  # noqa: E402  (fills the remaining settings; existing values are kept)
    jobenv.load()
else:
    import jobenv
    jobenv.load()

from app.cli import main  # noqa: E402

if not args or args[0] not in ("expire-members", "queue-renewal-reminders", "cancel-stale-payments",
                               "reconcile-payments", "cancel-unpaid-registrations", "run-daily-jobs",
                               "send-outbox"):
    sys.exit(__doc__)
sys.exit(main(args))
