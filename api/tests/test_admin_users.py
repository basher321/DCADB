"""BE-03 users and staff (specs/backend/03_staff_audit.md). Each test runs in a rolled-back transaction;
every user is made by the test with an @test.invalid email."""
import re
import uuid

import pytest
from sqlalchemy import text

from app.core.auth import CurrentUser
from app.core.errors import AppError
from app.services import staff_service

REASON = {"reason": "Test reason for this change"}


def _audit_count(db, uid, action):
    return db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :u AND action = :a"),
                      {"u": uid, "a": action}).scalar_one()


def _only_these_super_admins(db):
    """Staging sample data may hold super admins; demote them inside this rolled-back test."""
    db.execute(text("UPDATE dcab.users SET role = 'admin' WHERE role = 'super_admin'"))


def test_access(client, signed_in):
    some_id = str(uuid.uuid4())
    calls = [("get", "/v1/admin/users", None), ("get", f"/v1/admin/users/{some_id}", None),
             ("post", "/v1/admin/staff/invite", {"email": "x@test.invalid", "full_name": "X Y", "role": "finance"}),
             ("patch", f"/v1/admin/users/{some_id}/role", {"role": "member"}),
             ("post", f"/v1/admin/users/{some_id}/suspend", REASON),
             ("post", f"/v1/admin/users/{some_id}/restore", REASON),
             ("post", f"/v1/admin/users/{some_id}/archive", REASON),
             ("post", f"/v1/admin/users/{some_id}/unlock", None),
             ("get", "/v1/admin/audit-logs", None), ("get", "/v1/admin/audit-logs/recent", None)]
    for role in ("member", "finance", "content_editor"):
        _, _, h = signed_in(role)
        for method, path, body in calls:
            r = client.request(method, path, json=body, headers=h)
            assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden", (role, path)
    for method, path, body in calls:
        assert client.request(method, path, json=body).status_code == 401, path
    for role in ("admin", "super_admin"):
        _, _, h = signed_in(role)
        assert client.get("/v1/admin/users", headers=h).status_code == 200


def test_list_filters(client, signed_in):
    _, _, h = signed_in("admin")
    fid, femail, _ = signed_in("finance")
    signed_in("member", status="suspended")
    r = client.get("/v1/admin/users", params={"q": femail.upper()}, headers=h)
    assert r.status_code == 200 and [i["id"] for i in r.json()["items"]] == [fid] and r.json()["total"] == 1
    r = client.get("/v1/admin/users", params={"q": "test.invalid", "role": "finance", "limit": 100}, headers=h)
    assert fid in [i["id"] for i in r.json()["items"]] and all(i["role"] == "finance" for i in r.json()["items"])
    r = client.get("/v1/admin/users", params={"q": "test.invalid", "status": "suspended"}, headers=h)
    assert r.json()["total"] >= 1 and all(i["status"] == "suspended" for i in r.json()["items"])
    assert client.get("/v1/admin/users", params={"q": "%"}, headers=h).json()["total"] == 0
    assert client.get("/v1/admin/users", params={"limit": 101}, headers=h).status_code == 422
    assert client.get("/v1/admin/users", params={"role": "owner"}, headers=h).status_code == 422
    assert client.get("/v1/admin/users", params={"q": "x" * 101}, headers=h).status_code == 422
    page = client.get("/v1/admin/users", params={"limit": 5, "page": 2}, headers=h).json()
    assert page["page"] == 2 and page["limit"] == 5 and len(page["items"]) <= 5
    assert "password_hash" not in r.text and "$argon2id$" not in r.text
    detail = client.get(f"/v1/admin/users/{fid}", headers=h)
    assert detail.status_code == 200 and detail.json()["id"] == fid and detail.json()["recent_audit"] == []
    assert "password_hash" not in detail.text
    assert client.get(f"/v1/admin/users/{uuid.uuid4()}", headers=h).json()["error"]["code"] == "not_found"


def test_invite(client, db, signed_in, link_token):
    aid, _, admin_h = signed_in("admin")
    _, _, super_h = signed_in("super_admin")
    r = client.post("/v1/admin/staff/invite", json={"email": "New.Finance@Test.invalid", "full_name": "New Finance",
                                                    "role": "finance"}, headers=admin_h)
    assert r.status_code == 201, r.text
    new = r.json()
    assert new["role"] == "finance" and new["status"] == "pending_verification" and "password_hash" not in r.text
    m = db.execute(text("SELECT template, is_mandatory, body, payload FROM dcab.outbound_messages WHERE user_id = :u"),
                   {"u": new["id"]}).one()
    assert m.template == "auth.staff_invite" and m.is_mandatory and "token=" not in m.body
    assert set(m.payload) == {"link_enc"}
    t = db.execute(text("SELECT purpose, token_hash, expires_at - created_at AS life FROM dcab.auth_tokens "
                        "WHERE user_id = :u"), {"u": new["id"]}).one()
    assert t.purpose == "reset_password" and re.fullmatch(r"[0-9a-f]{64}", t.token_hash)
    assert 71 * 3600 < t.life.total_seconds() <= 72 * 3600 + 60
    audit = db.execute(text("""SELECT actor_user_id, actor_role, details FROM dcab.audit_logs
                               WHERE entity_id = :u AND action = 'staff.invited'"""), {"u": new["id"]}).one()
    assert str(audit.actor_user_id) == aid and audit.actor_role == "admin" and audit.details == {"role": "finance"}

    body = {"email": "new.admin@test.invalid", "full_name": "New Admin", "role": "admin"}
    r = client.post("/v1/admin/staff/invite", json=body, headers=admin_h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"
    assert client.post("/v1/admin/staff/invite", json=body, headers=super_h).status_code == 201
    body = {"email": "new.super@test.invalid", "full_name": "New Super", "role": "super_admin"}
    r = client.post("/v1/admin/staff/invite", json=body, headers=admin_h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"
    r = client.post("/v1/admin/staff/invite", json=body, headers=super_h)
    assert r.status_code == 201 and r.json()["role"] == "super_admin"

    dup = client.post("/v1/admin/staff/invite", json={"email": "NEW.FINANCE@test.invalid", "full_name": "Other",
                                                      "role": "content_editor"}, headers=admin_h)
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "email_exists"
    again = client.post("/v1/admin/staff/invite", json={"email": "new.finance@test.invalid",
                                                        "full_name": "New Finance", "role": "finance"},
                        headers=admin_h)
    assert again.status_code == 201  # resend to a still-pending invite: a second token, the first kept
    assert db.execute(text("SELECT count(*) FROM dcab.auth_tokens WHERE user_id = :u"),
                      {"u": new["id"]}).scalar_one() == 2

    token = link_token(new["id"], "auth.staff_invite")
    r = client.post("/v1/auth/password/reset", json={"token": token, "new_password": "Staff-Password-12"})
    assert r.status_code == 200, r.text
    u = db.execute(text("SELECT status, email_verified_at FROM dcab.users WHERE id = :u"), {"u": new["id"]}).one()
    assert u.status == "active" and u.email_verified_at is not None
    login = client.post("/v1/auth/login", json={"email": "new.finance@test.invalid", "password": "Staff-Password-12"})
    assert login.status_code == 200 and login.json()["user"]["role"] == "finance"


def test_role_changes(client, db, signed_in):
    _only_these_super_admins(db)
    s1, _, s1_h = signed_in("super_admin")
    s2, _, _ = signed_in("super_admin")
    aid, _, admin_h = signed_in("admin")
    mid, _, _ = signed_in("member")

    r = client.patch(f"/v1/admin/users/{s1}/role", json={"role": "admin"}, headers=s1_h)
    assert r.status_code == 400 and r.json()["error"]["code"] == "cannot_change_self"
    r = client.patch(f"/v1/admin/users/{mid}/role", json={"role": "admin"}, headers=admin_h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"
    r = client.patch(f"/v1/admin/users/{mid}/role", json={"role": "finance"}, headers=admin_h)
    assert r.status_code == 200 and r.json()["role"] == "finance"
    a = db.execute(text("SELECT actor_role, details FROM dcab.audit_logs WHERE entity_id = :u "
                        "AND action = 'user.role_changed'"), {"u": mid}).one()
    assert a.actor_role == "admin" and a.details == {"from": "member", "to": "finance"}

    r = client.patch(f"/v1/admin/users/{s2}/role", json={"role": "admin"}, headers=s1_h)
    assert r.status_code == 200 and r.json()["role"] == "admin"
    assert db.execute(text("SELECT count(*) FROM dcab.users WHERE role = 'super_admin' AND status = 'active'"))\
        .scalar_one() == 1

    before = _audit_count(db, mid, "user.role_changed")
    r = client.patch(f"/v1/admin/users/{mid}/role", json={"role": "finance"}, headers=admin_h)
    assert r.status_code == 200 and _audit_count(db, mid, "user.role_changed") == before
    assert client.patch(f"/v1/admin/users/{mid}/role", json={"role": "owner"}, headers=admin_h).status_code == 422


def test_last_super_admin_under_lock(db, signed_in):
    """What the second of two simultaneous demotions sees once it gets the row locks: its own
    account was just demoted (committed by the first), so the target is the last active
    super_admin -> 409 and nothing changes."""
    _only_these_super_admins(db)
    s1, s1_email, _ = signed_in("super_admin")
    s2, _, _ = signed_in("super_admin")
    db.execute(text("UPDATE dcab.users SET role = 'admin' WHERE id = :u"), {"u": s1})  # the other request's change
    stale_actor = CurrentUser(id=s1, email=s1_email, full_name="Test super_admin", phone=None, role="super_admin",
                              status="active", email_verified_at=None, session_id=str(uuid.uuid4()))
    for call in (lambda: staff_service.change_role(db, actor=stale_actor, target_id=s2, role="admin", ip=None),
                 lambda: staff_service.set_status(db, actor=stale_actor, target_id=s2, action="suspend",
                                                  reason="Testing the lock", ip=None),
                 lambda: staff_service.set_status(db, actor=stale_actor, target_id=s2, action="archive",
                                                  reason="Testing the lock", ip=None)):
        with pytest.raises(AppError) as e:
            call()
        assert e.value.code == "last_super_admin"
    assert db.execute(text("SELECT role, status FROM dcab.users WHERE id = :u"), {"u": s2}).one() \
        == ("super_admin", "active")


def test_status_changes(client, db, signed_in):
    aid, _, admin_h = signed_in("admin")
    _, _, super_h = signed_in("super_admin")
    mid, _, member_h = signed_in("member")
    assert client.get("/v1/auth/me", headers=member_h).status_code == 200

    r = client.post(f"/v1/admin/users/{mid}/suspend", json=REASON, headers=admin_h)
    assert r.status_code == 200 and r.json()["status"] == "suspended"
    assert client.get("/v1/auth/me", headers=member_h).status_code == 401
    assert db.execute(text("SELECT count(*) FROM dcab.user_sessions WHERE user_id = :u AND revoked_at IS NULL"),
                      {"u": mid}).scalar_one() == 0
    a = db.execute(text("SELECT details FROM dcab.audit_logs WHERE entity_id = :u AND action = 'user.suspended'"),
                   {"u": mid}).scalar_one()
    assert a == {"reason": REASON["reason"], "from_status": "active"}

    again = client.post(f"/v1/admin/users/{mid}/suspend", json=REASON, headers=admin_h)
    assert again.status_code == 409 and again.json()["error"]["details"] == {"status": "suspended"}

    db.execute(text("UPDATE dcab.users SET failed_login_count = 3, locked_until = now() + interval '10 minutes' "
                    "WHERE id = :u"), {"u": mid})
    r = client.post(f"/v1/admin/users/{mid}/restore", json=REASON, headers=admin_h)
    assert r.status_code == 200 and r.json()["status"] == "active" and r.json()["locked_until"] is None
    assert db.execute(text("SELECT failed_login_count FROM dcab.users WHERE id = :u"), {"u": mid}).scalar_one() == 0

    r = client.post(f"/v1/admin/users/{mid}/archive", json=REASON, headers=admin_h)
    assert r.status_code == 200 and r.json()["status"] == "archived" and r.json()["archived_at"]
    r = client.post(f"/v1/admin/users/{mid}/restore", json=REASON, headers=admin_h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "invalid_status"

    sid, _, _ = signed_in("super_admin")
    r = client.post(f"/v1/admin/users/{sid}/suspend", json=REASON, headers=admin_h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"
    assert client.post(f"/v1/admin/users/{sid}/suspend", json=REASON, headers=super_h).status_code == 200
    r = client.post(f"/v1/admin/users/{mid}/suspend", json={"reason": "no"}, headers=admin_h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    r = client.post(f"/v1/admin/users/{aid}/suspend", json=REASON, headers=admin_h)
    assert r.status_code == 400 and r.json()["error"]["code"] == "cannot_change_self"


def test_unlock(client, db, signed_in):
    _, _, admin_h = signed_in("admin")
    mid, _, _ = signed_in("member")
    db.execute(text("UPDATE dcab.users SET failed_login_count = 4, locked_until = now() + interval '10 minutes' "
                    "WHERE id = :u"), {"u": mid})
    r = client.post(f"/v1/admin/users/{mid}/unlock", headers=admin_h)
    assert r.status_code == 200 and r.json()["locked_until"] is None
    assert _audit_count(db, mid, "user.unlocked") == 1
    sid, _, _ = signed_in("super_admin")
    assert client.post(f"/v1/admin/users/{sid}/unlock", headers=admin_h).status_code == 403
