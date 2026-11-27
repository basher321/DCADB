"""BE-11 client address (specs/backend/11_go_live.md contract 10, adapted): on this host LiteSpeed hands
the real client address to the app (REMOTE_ADDR -> the ASGI client), so the API uses that address and
never a client-sent X-Forwarded-For. Rate limits and contact_messages.ip use it. Rolled back."""
import secrets

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.auth import client_ip
from app.db import get_db
from app.main import app


def _form():
    return {"name": "Test Sender", "email": f"ip{secrets.token_hex(4)}@realmail.example.org",
            "subject": "IP check", "message": "Hello, checking the address."}


def test_client_ip_is_the_server_resolved_address():
    class Req:
        client = type("C", (), {"host": "198.51.100.7"})()
        headers = {"x-forwarded-for": "6.6.6.6"}
    assert client_ip(Req()) == "198.51.100.7"


def test_spoofed_forwarded_for_is_ignored(db):
    app.dependency_overrides[get_db] = lambda: db
    try:
        tc = TestClient(app, client=("198.51.100.7", 40000))
        form = _form()
        r = tc.post("/v1/contact", json=form, headers={"X-Forwarded-For": "6.6.6.6", "X-Real-IP": "6.6.6.6"})
        assert r.status_code == 201
        ip = db.execute(text("SELECT host(ip) FROM dcab.contact_messages WHERE email = :e"),
                        {"e": form["email"]}).scalar_one()
        assert ip == "198.51.100.7"
    finally:
        app.dependency_overrides.clear()


def test_rate_limit_counts_the_real_address(db):
    """Changing X-Forwarded-For does not give a fresh assistant allowance."""
    app.dependency_overrides[get_db] = lambda: db
    try:
        tc = TestClient(app, client=("198.51.100.8", 40000))
        for i in range(20):
            assert tc.post("/v1/assistant/ask", json={"question": "fees"},
                           headers={"X-Forwarded-For": f"10.0.0.{i}"}).status_code == 200
        r = tc.post("/v1/assistant/ask", json={"question": "fees"}, headers={"X-Forwarded-For": "10.0.1.1"})
        assert r.status_code == 429
    finally:
        app.dependency_overrides.clear()
