"""BE-05 admin member database (rolled back)."""
import uuid
from datetime import timedelta

from sqlalchemy import text

from app.core.numbers import dhaka_today

REASON = {"reason": "Admin test reason"}


def test_access(client, signed_in, make_member):
    m = make_member()
    mid = m["member_id"]
    for role in ("member", "content_editor"):
        _, _, h = signed_in(role)
        for method, path, body in [("get", "/v1/admin/members", None), ("get", f"/v1/admin/members/{mid}", None),
                                   ("patch", f"/v1/admin/members/{mid}", {"city": "X"}),
                                   ("post", f"/v1/admin/members/{mid}/suspend", REASON),
                                   ("get", "/v1/admin/change-requests", None)]:
            assert client.request(method, path, json=body, headers=h).status_code == 403, (role, path)
    _, _, fin = signed_in("finance")
    assert client.get("/v1/admin/members", headers=fin).status_code == 200
    assert client.get(f"/v1/admin/members/{mid}", headers=fin).status_code == 200
    assert client.patch(f"/v1/admin/members/{mid}", json={"city": "X"}, headers=fin).status_code == 403
    assert client.post(f"/v1/admin/members/{mid}/suspend", json=REASON, headers=fin).status_code == 403


def test_list_filters_and_detail(client, db, signed_in, make_member):
    _, _, h = signed_in("admin")
    soon = make_member(valid_until=dhaka_today() + timedelta(days=10), name="Soon Expiring")
    later = make_member(valid_until=dhaka_today() + timedelta(days=200), name="Later Expiring")
    r = client.get("/v1/admin/members", params={"q": "Expiring", "expiring_within_days": 30, "limit": 100}, headers=h)
    ids = [i["id"] for i in r.json()["items"]]
    assert soon["member_id"] in ids and later["member_id"] not in ids
    r = client.get("/v1/admin/members", params={"q": soon["email"]}, headers=h).json()
    assert [i["member_no"] for i in r["items"]] == [soon["member_no"]]
    nos = [i["member_no"] for i in client.get("/v1/admin/members", params={"limit": 50}, headers=h).json()["items"]]
    assert nos == sorted(nos)
    d = client.get(f"/v1/admin/members/{soon['member_id']}", headers=h)
    assert d.status_code == 200 and d.json()["email"] == soon["email"] and len(d.json()["periods"]) == 1
    assert "password_hash" not in d.text
    assert client.get(f"/v1/admin/members/{uuid.uuid4()}", headers=h).status_code == 404


def test_edit_and_status_changes(client, db, signed_in, make_member):
    _, _, h = signed_in("admin")
    m = make_member()
    r = client.patch(f"/v1/admin/members/{m['member_id']}", json={"full_name": "Renamed Person"}, headers=h)
    assert r.status_code == 200 and r.json()["full_name"] == "Renamed Person"
    a = db.execute(text("SELECT details FROM dcab.audit_logs WHERE entity_id = :m AND action = 'member.updated'"),
                   {"m": m["member_id"]}).scalar_one()
    assert a["changed"]["full_name"] == ["Test Member", "Renamed Person"]

    r = client.post(f"/v1/admin/members/{m['member_id']}/suspend", json={"reason": "no"}, headers=h)
    assert r.status_code == 422
    r = client.post(f"/v1/admin/members/{m['member_id']}/suspend", json=REASON, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "suspended"
    assert client.get("/v1/me/member", headers=m["headers"]).status_code == 200  # portal still opens
    r = client.post(f"/v1/admin/members/{m['member_id']}/suspend", json=REASON, headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "invalid_status"
    assert client.post(f"/v1/admin/members/{m['member_id']}/restore", json=REASON, headers=h).json()["status"] == "active"

    past = make_member(valid_until=dhaka_today() - timedelta(days=5))
    client.post(f"/v1/admin/members/{past['member_id']}/suspend", json=REASON, headers=h)
    r = client.post(f"/v1/admin/members/{past['member_id']}/restore", json=REASON, headers=h)
    assert r.json()["status"] == "expired"
    r = client.post(f"/v1/admin/members/{past['member_id']}/archive", json=REASON, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "terminated"
    actions = db.execute(text("SELECT action FROM dcab.audit_logs WHERE entity_id = :m ORDER BY action"),
                         {"m": past["member_id"]}).scalars().all()
    assert actions == ["member.archived", "member.restored", "member.suspended"]
