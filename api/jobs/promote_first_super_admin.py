"""Make the owner's registered account the first super admin (host adaptation of BE-02 step 8).

usage (cPanel runner, live settings from ~/.dcab_api.env): promote_first_super_admin.py <email>
No password is asked for or shown: the owner chose it when registering on the website.
Refuses if any super admin already exists. See app/cli.py.
"""
import sys

import jobenv

jobenv.load()

from app.cli import run_promote  # noqa: E402

if len(sys.argv) != 2 or "@" not in sys.argv[1]:
    sys.exit("usage: promote_first_super_admin.py <email>")
sys.exit(run_promote(sys.argv[1]))
