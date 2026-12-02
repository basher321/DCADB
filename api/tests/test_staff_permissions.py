"""BE-18 staff permissions per person (specs/backend/18_staff_permissions.md, DB-24).
On staging, rolled back. The old role rules are written out here on purpose (not read from
app.core.permissions), so the test proves the defaults did not move anyone's access."""
import secrets
import uuid

import pytest
from sqlalchemy import text

from app.core import cache

RAND = str(uuid.uuid4())

# area -> a route that needs exactly that area (method, path, json body)
PROBES = {
    "applications": ("GET", "/v1/admin/applications", None),
    "members_view": ("GET", "/v1/admin/members", None),
    "members_edit": ("PATCH", f"/v1/admin/members/{RAND}", {}),
    "categories": ("GET", "/v1/admin/membership-categories", None),
    "finance": ("GET", "/v1/admin/payments", None),
    "finance_reverse": ("POST", f"/v1/admin/payments/{RAND}/reverse", {}),
    "content": ("GET", "/v1/admin/pages", None),
    "events": ("GET", "/v1/admin/events", None),
    "committees": ("GET", "/v1/admin/committees", None),
    "messages": ("GET", "/v1/admin/contact-messages", None),
    "broadcasts": ("GET", "/v1/admin/outbox", None),
    "assistant": ("GET", "/v1/admin/assistant/answers", None),
    "reports": ("GET", "/v1/admin/reports/members-by-division", None),
    "audit": ("GET", "/v1/admin/audit-logs", None),
    "site_settings": ("GET", "/v1/admin/site-settings", None),
    "users": ("GET", "/v1/admin/users", None),
}
# the role rules before BE-18
OLD = {
    "admin": set(PROBES),
    "finance": {"members_view", "finance"},
    "content_editor": {"content", "events", "committees", "messages", "assistant"},
}


def call(client, h, area):
    method, path, body = PROBES[area]
    return client.request(method, path, json=body, headers=h).status_code


@pytest.fixture(autouse=True)
def _no_dashboard_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.mark.parametrize("role", ["admin", "finance", "content_editor"])
def test_defaults_equal_the_old_role_rules(client, signed_in, role):
    _, _, h = signed_in(role)
    me = client.get("/v1/auth/me", headers=h).json()["user"]
    assert set(me["permissions"]) == OLD[role]
    for area in PROBES:
        code = call(client, h, area)
        assert (code != 403) == (area in OLD[role]), (role, area, code)


def test_members_and_super_admin(client, signed_in):
    _, _, m = signed_in("member")
    assert client.get("/v1/auth/me", headers=m).json()["user"]["permissions"] == []
    assert call(client, m, "content") == 403
    _, _, s = signed_in("super_admin")
    assert set(client.get("/v1/auth/me", headers=s).json()["user"]["permissions"]) == set(PROBES)
    assert client.get("/v1/auth/session", headers=s).json()["user"]["permissions"]


def test_add_and_remove_areas(client, db, signed_in):
    sid, _, s = signed_in("super_admin")
    fid, _, f = signed_in("finance")
    aid, _, a = signed_in("admin")

    # finance + content: can now post a notice
    assert call(client, f, "content") == 403
    r = client.put(f"/v1/admin/users/{fid}/permissions", json={"permissions": ["members_view", "finance", "content"]},
                   headers=s)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["editable"] is True and body["role"] == "finance"
    item = {i["key"]: i for i in body["items"]}
    assert item["content"] == {"key": "content", "label": item["content"]["label"], "default": False, "allowed": True}
    assert item["finance"]["default"] is True and item["finance"]["allowed"] is True
    slug = f"perm-{secrets.token_hex(4)}"
    r = client.post("/v1/admin/posts", json={"slug": slug, "kind": "notice", "title": "Notice from finance"},
                    headers=f)
    assert r.status_code == 201, r.text
    assert call(client, f, "events") == 403  # only what was added

    # admin - applications: closed at once (no new sign-in)
    assert call(client, a, "applications") != 403
    keep = [k for k in PROBES if k != "applications"]
    assert client.put(f"/v1/admin/users/{aid}/permissions", json={"permissions": keep}, headers=s).status_code == 200
    assert call(client, a, "applications") == 403
    assert client.get(f"/v1/files/application-documents/{RAND}", headers=a).status_code == 404
    assert "applications" not in client.get("/v1/auth/me", headers=a).json()["user"]["permissions"]

    stored = db.execute(text("SELECT grants, denies FROM dcab.staff_permissions WHERE user_id = :u"),
                        {"u": aid}).mappings().one()
    assert stored["grants"] == [] and stored["denies"] == ["applications"]

    audit = db.execute(text("""SELECT actor_user_id, details FROM dcab.audit_logs
                               WHERE action = 'user.permissions_changed' AND entity_id = :u"""),
                       {"u": fid}).mappings().all()
    assert len(audit) == 1 and str(audit[0]["actor_user_id"]) == sid
    assert audit[0]["details"]["added"] == ["content"] and audit[0]["details"]["removed"] == []

    # the same list again changes nothing and writes no audit row
    client.put(f"/v1/admin/users/{fid}/permissions", json={"permissions": ["members_view", "finance", "content"]},
               headers=s)
    assert db.execute(text("""SELECT count(*) FROM dcab.audit_logs
                              WHERE action = 'user.permissions_changed' AND entity_id = :u"""),
                      {"u": fid}).scalar_one() == 1


def test_revenue_and_engagement_need_either_area(client, signed_in):
    sid, _, s = signed_in("super_admin")
    cid, _, c = signed_in("content_editor")
    q = "?from=2026-01-01&to=2026-01-31"
    assert client.get(f"/v1/admin/reports/engagement{q}", headers=c).status_code == 200
    assert client.get(f"/v1/admin/reports/revenue{q}", headers=c).status_code == 403
    client.put(f"/v1/admin/users/{cid}/permissions", json={"permissions": ["content", "reports"]}, headers=s)
    assert client.get(f"/v1/admin/reports/revenue{q}", headers=c).status_code == 200
    assert client.get(f"/v1/admin/reports/engagement{q}", headers=c).status_code == 200


def test_only_super_admin_and_only_staff(client, signed_in):
    sid, _, s = signed_in("super_admin")
    aid, _, a = signed_in("admin")
    fid, _, _ = signed_in("finance")
    mid, _, _ = signed_in("member")
    s2, _, _ = signed_in("super_admin")
    # an admin (who has "users") cannot read or change permissions
    assert client.get(f"/v1/admin/users/{fid}/permissions", headers=a).status_code == 403
    assert client.put(f"/v1/admin/users/{fid}/permissions", json={"permissions": []}, headers=a).status_code == 403
    # not self, not a member, not a super admin, no unknown key, no extra field
    assert client.put(f"/v1/admin/users/{sid}/permissions", json={"permissions": []}, headers=s).status_code == 400
    r = client.put(f"/v1/admin/users/{mid}/permissions", json={"permissions": ["content"]}, headers=s)
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_staff"
    assert client.put(f"/v1/admin/users/{s2}/permissions", json={"permissions": []}, headers=s).status_code == 409
    assert client.put(f"/v1/admin/users/{fid}/permissions", json={"permissions": ["root"]},
                      headers=s).status_code == 422
    assert client.put(f"/v1/admin/users/{fid}/permissions", json={"permissions": [], "x": 1},
                      headers=s).status_code == 422
    assert client.get(f"/v1/admin/users/{RAND}/permissions", headers=s).status_code == 404
    got = client.get(f"/v1/admin/users/{mid}/permissions", headers=s).json()
    assert got["editable"] is False and not any(i["allowed"] for i in got["items"])


def test_role_change_resets_the_list(client, db, signed_in):
    _, _, s = signed_in("super_admin")
    fid, _, f = signed_in("finance")
    client.put(f"/v1/admin/users/{fid}/permissions", json={"permissions": ["finance", "content"]}, headers=s)
    assert client.patch(f"/v1/admin/users/{fid}/role", json={"role": "content_editor"}, headers=s).status_code == 200
    assert set(client.get("/v1/auth/me", headers=f).json()["user"]["permissions"]) == OLD["content_editor"]
    row = db.execute(text("""SELECT details FROM dcab.audit_logs WHERE action = 'user.role_changed'
                             AND entity_id = :u"""), {"u": fid}).scalar_one()
    assert row["permissions_reset"] is True


def test_dashboard_sections_follow_permissions(client, signed_in):
    _, _, s = signed_in("super_admin")
    fid, _, f = signed_in("finance")
    assert set(client.get("/v1/admin/dashboard", headers=f).json()) == {"members", "money"}
    client.put(f"/v1/admin/users/{fid}/permissions", json={"permissions": ["members_view", "messages"]}, headers=s)
    assert set(client.get("/v1/admin/dashboard", headers=f).json()) == {"members", "inbox"}
