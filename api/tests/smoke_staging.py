"""BE-05 acceptance check against the staging sample data (host adaptation of the guide's dev
server on 127.0.0.1): read-only GET requests through TestClient, run on the server via the cPanel
runner. Prints the three answers (made-up sample data only)."""
import json
import os
import pathlib
import sys

conf = json.loads(pathlib.Path(os.path.expanduser("~/.dcab_db.json")).read_text())
os.environ.update({
    "PG_DB": conf["databases"]["staging"], "PG_USER": conf["roles"]["app"]["user"],
    "PG_PASS": conf["roles"]["app"]["password"], "PG_HOST": "localhost", "DCAB_ENV": "staging",
    "DCAB_EXPECTED_DB": conf["databases"]["staging"], "DCAB_APP_ROLE": conf["roles"]["app"]["user"],
    "OUTBOX_LINK_KEY": "b3V0Ym94LWxpbmsta2V5LWZvci10ZXN0cy1vbmx5LTA=", "PUBLIC_BASE_URL": "https://dcaban.org",
    "STORAGE_ROOT": os.path.expanduser("~/dcab_files/staging"), "LOG_LEVEL": "WARNING",
})
API = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(API))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

c = TestClient(app, client=("127.0.0.1", 50000))
print("stats:", c.get("/v1/membership/stats").text)
print("directory:", c.get("/v1/directory", params={"q": "rahman", "limit": 5}).text[:1500])
with SessionLocal() as db:
    code = db.execute(text("SELECT verify_code FROM dcab.member_verification_v WHERE is_valid LIMIT 1")).scalar_one()
print("verify:", c.get(f"/v1/verify/{code}").text)
