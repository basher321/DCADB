"""BE-01 foundation tests (specs/api/04_foundation.md): health, error shape, request ids,
log redaction, money formatting, database identity guard."""
import json
import logging
import pathlib
import uuid

import pytest
from pydantic import BaseModel

from app.core.errors import AppError
from app.core.logging import JsonFormatter
from app.core.money import format_taka
from app.core.timeutil import DHAKA, dhaka_year, now_utc, to_dhaka
from app.db import WrongDatabase, check_identity
from app.main import app


class _Body(BaseModel):
    count: int


def _boom():
    raise ValueError("secret internal detail")


def _app_error():
    raise AppError("membership_closed", "applications are closed", 409, {"reason": "test"})


def _validated(body: _Body):
    return body


for path, fn, methods in [("/__test/boom", _boom, ["GET"]), ("/__test/app-error", _app_error, ["GET"]),
                          ("/__test/validated", _validated, ["POST"])]:
    if not any(getattr(r, "path", None) == path for r in app.router.routes):
        app.add_api_route(path, fn, methods=methods)


def is_error_shape(body: dict, code: str) -> bool:
    e = body.get("error", {})
    return set(e) == {"code", "message", "details", "request_id"} and e["code"] == code and uuid.UUID(e["request_id"])


def newest_migration() -> str:
    here = pathlib.Path(__file__).resolve()
    for root in (here.parents[1] / "db", here.parents[2] / "db"):
        if (root / "migrations").is_dir():
            return max(p.name for p in (root / "migrations").glob("*.sql"))
    pytest.skip("db/migrations not found next to the API")


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok" and r.json()["env"] in ("staging", "production")


def test_health_db_latest_migration(client):
    r = client.get("/api/health/db")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok", "latest_migration": newest_migration()}


def test_unknown_path_404_shape(client):
    r = client.get("/nothing-here")
    assert r.status_code == 404 and is_error_shape(r.json(), "not_found")


def test_unhandled_error_is_safe_500(client):
    r = client.get("/__test/boom")
    assert r.status_code == 500 and is_error_shape(r.json(), "internal_error")
    assert "ValueError" not in r.text and "secret internal detail" not in r.text
    assert r.json()["error"]["message"] == "Something went wrong. Please try again."
    assert r.headers["x-request-id"] == r.json()["error"]["request_id"]


def test_app_error_and_validation_error(client):
    r = client.get("/__test/app-error")
    assert r.status_code == 409 and is_error_shape(r.json(), "membership_closed")
    assert r.json()["error"]["details"] == {"reason": "test"}
    r = client.post("/__test/validated", json={"count": "many"})
    assert r.status_code == 422 and is_error_shape(r.json(), "validation_error")
    assert r.json()["error"]["details"]["fields"][0]["field"] == "count"


def test_existing_errors_use_the_shape(client):
    assert is_error_shape(client.get("/v1/auth/me").json(), "not_authenticated")
    assert is_error_shape(client.get("/v1/public/pages/no-such-page").json(), "not_found")


def test_request_id_kept_or_replaced(client):
    rid = str(uuid.uuid4())
    assert client.get("/api/health", headers={"X-Request-ID": rid}).headers["x-request-id"] == rid
    replaced = client.get("/api/health", headers={"X-Request-ID": "abc"}).headers["x-request-id"]
    assert replaced != "abc" and uuid.UUID(replaced)
    r = client.get("/nothing-here", headers={"X-Request-ID": rid})
    assert r.headers["x-request-id"] == rid and r.json()["error"]["request_id"] == rid


def test_logging_redacts_secrets():
    record = logging.makeLogRecord({"name": "dcab.test", "levelno": logging.INFO, "levelname": "INFO",
                                    "msg": "connecting to postgresql://user:pw@host/db with Bearer abc.def",
                                    "password": "x-secret-pass", "token": "y-secret-token",
                                    "path": "/v1/public/home"})
    line = JsonFormatter().format(record)
    data = json.loads(line)
    assert "x-secret-pass" not in line and "y-secret-token" not in line and ":pw@" not in line
    assert "abc.def" not in line
    assert data["password"] == "[redacted]" and data["token"] == "[redacted]" and data["path"] == "/v1/public/home"
    assert {"time", "level", "logger", "message", "request_id"} <= set(data)


def test_money():
    assert format_taka(200000) == "৳2,000"
    assert format_taka(5) == "৳0.05"
    assert format_taka(250050) == "৳2,500.50"
    with pytest.raises(ValueError):
        format_taka(-1)
    with pytest.raises(TypeError):
        format_taka(20.5)
    with pytest.raises(TypeError):
        format_taka(True)


def test_time_helpers():
    assert to_dhaka(now_utc()).utcoffset().total_seconds() == 6 * 3600
    assert dhaka_year() >= 2026 and DHAKA.key == "Asia/Dhaka"
    with pytest.raises(ValueError):
        to_dhaka(now_utc().replace(tzinfo=None))


def test_startup_guard():
    check_identity(("dcenter_staging", "dcenter_app", "dcab"), "dcenter_staging", "dcenter_app")
    for found in [("other_db", "dcenter_app", "dcab"), ("dcenter_staging", "dcenter_migrator", "dcab"),
                  ("dcenter_staging", "dcenter_app", "public")]:
        with pytest.raises(WrongDatabase):
            check_identity(found, "dcenter_staging", "dcenter_app")
