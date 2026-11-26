"""BE-02 require_roles (specs/backend/02_auth.md): a route guarded by require_roles("finance")."""
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core import errors
from app.core.auth import COOKIE, require_roles
from app.db import get_db

probe = FastAPI()
errors.install(probe)


@probe.get("/finance-only")
def finance_only(user=Depends(require_roles("finance"))):
    return {"ok": True, "role": user.role}


@pytest.fixture()
def probe_client(db):
    probe.dependency_overrides[get_db] = lambda: db
    try:
        yield TestClient(probe)
    finally:
        probe.dependency_overrides.clear()


def _cookie_for(client, make_user, role):
    _, email, password = make_user(role=role)
    client.cookies.clear()
    assert client.post("/v1/auth/login", json={"email": email, "password": password}).status_code == 200
    return {"Cookie": f"{COOKIE}={client.cookies[COOKIE]}"}


def test_require_roles(client, make_user, probe_client):
    r = probe_client.get("/finance-only")
    assert r.status_code == 401 and r.json()["error"]["code"] == "not_signed_in"
    r = probe_client.get("/finance-only", headers=_cookie_for(client, make_user, "member"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"
    assert probe_client.get("/finance-only", headers=_cookie_for(client, make_user, "finance")).status_code == 200
    assert probe_client.get("/finance-only", headers=_cookie_for(client, make_user, "super_admin")).status_code == 200
    r = probe_client.get("/finance-only", headers=_cookie_for(client, make_user, "admin"))
    assert r.status_code == 403
