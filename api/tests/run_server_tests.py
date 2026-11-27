"""Run the API tests ON THE SERVER against dcenter_staging, as the app role.

Started by tools/test_api.py through the cPanel Python app runner. Credentials come from
~/.dcab_db.json (never printed). The live database is never used by tests.
"""
import json
import os
import pathlib
import sys

conf = json.loads(pathlib.Path(os.path.expanduser("~/.dcab_db.json")).read_text())
os.environ.update({
    "PG_DB": conf["databases"]["staging"],
    "PG_USER": conf["roles"]["app"]["user"],
    "PG_PASS": conf["roles"]["app"]["password"],
    "PG_HOST": "localhost",
    "COOKIE_SECURE": "0",  # the test client talks plain http
    "SESSION_DAYS": "7",
    "STORAGE_ROOT": os.path.expanduser("~/dcab_files/staging"),  # tests then switch to a pytest tmp_path
    "UPLOAD_MAX_BYTES": "5242880",
    "SSLCOMMERZ_SANDBOX": "true",
    "API_PUBLIC_URL": "https://api.dcaban.org",
    "MAIL_MODE": "off",  # tests switch modes themselves; the fake SMTP server never reaches the network
    "SMS_MODE": "off",
    "PUBLIC_BASE_URL": "https://dcaban.org",
    "OUTBOX_LINK_KEY": "b3V0Ym94LWxpbmsta2V5LWZvci10ZXN0cy1vbmx5LTA=",  # test-only key
    "SESSION_COOKIE_DOMAIN": "",
    "DCAB_ENV": "staging",
    "DCAB_EXPECTED_DB": conf["databases"]["staging"],
    "DCAB_APP_ROLE": conf["roles"]["app"]["user"],
    "APP_ENCRYPTION_KEY": "dGVzdC1rZXktZm9yLXN0YWdpbmctdGVzdHMtb25seTA=",  # test-only key
})
if os.environ["PG_DB"] == conf["databases"]["live"]:
    sys.exit("refused: tests never run against the live database")

API = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(API))
os.chdir(API)

import pytest  # noqa: E402

sys.exit(pytest.main(["-q", "-p", "no:cacheprovider", "tests"] + sys.argv[1:]))
