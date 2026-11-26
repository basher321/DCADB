"""BE-07 admin events: create, cancel, CSV, promote, the 24-hour job and the overview (rolled back)."""
from sqlalchemy import text

from app.services import registration_service


def test_create_publish_cancel(client, db, make_member, signed_in):
    _, _, staff = signed_in("content_editor")
    body = {"title": "Admin Created Event", "kind": "workshop", "mode": "in_person", "venue_name": "Hall A",
            "audience": "public", "fee_member_poisha": 0, "fee_public_poisha": 50000,
            "starts_at": "2099-01-10T10:00:00+06:00", "ends_at": "2099-01-10T13:00:00+06:00"}
    r = client.post("/v1/admin/events", json=body, headers=staff)
    assert r.status_code == 201 and r.json()["slug"].startswith("admin-created-event") and r.json()["status"] == "draft"
    eid = r.json()["id"]
    assert client.post(f"/v1/admin/events/{eid}/publish", headers=staff).json()["status"] == "published"
    m = make_member()
    nm_uid, _, nm = signed_in("member")
    slug = r.json()["slug"]
    client.post(f"/v1/events/{slug}/register", json={}, headers=m["headers"])
    paid = client.post(f"/v1/events/{slug}/register", json={}, headers=nm).json()
    r = client.post(f"/v1/admin/events/{eid}/cancel", json={"reason": "Venue unavailable"}, headers=staff)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert db.execute(text("SELECT status FROM dcab.invoices WHERE id = :i"), {"i": paid["invoice_id"]}).scalar_one() \
        == "cancelled"
    for uid in (m["user_id"], nm_uid):
        assert db.execute(text("SELECT count(*) FROM dcab.outbound_messages WHERE user_id = :u AND template = "
                               "'event.cancelled'"), {"u": uid}).scalar_one() == 1
    bad = client.post("/v1/admin/events", json={**body, "venue_name": None}, headers=staff)
    assert bad.status_code == 422
    _, _, member = signed_in("member")
    assert client.post("/v1/admin/events", json=body, headers=member).status_code == 403


def test_csv_and_promote(client, db, make_event, make_member, signed_in):
    _, _, staff = signed_in("admin")
    e = make_event(capacity=1)
    first = client.post(f"/v1/events/{e['slug']}/register", json={}, headers=make_member()["headers"]).json()
    w = client.post(f"/v1/events/{e['slug']}/register", json={"join_waitlist": True},
                    headers=make_member()["headers"]).json()
    r = client.post(f"/v1/admin/registrations/{w['registration_id']}/promote", headers=staff)
    assert r.status_code == 409 and r.json()["error"]["code"] == "event_full"
    db.execute(text("UPDATE dcab.event_registrations SET status = 'cancelled', cancelled_at = now(), confirmed_at = NULL WHERE id = :r"),
               {"r": first["registration_id"]})
    r = client.post(f"/v1/admin/registrations/{w['registration_id']}/promote", headers=staff)
    assert r.status_code == 200 and r.json()["status"] == "confirmed"
    csv_r = client.get(f"/v1/admin/events/{e['id']}/registrations.csv", headers=staff)
    lines = csv_r.content.decode().splitlines()
    assert lines[0] == "name,email,phone,status,ticket_code,checked_in_at" and len(lines) == 3
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :e AND action = 'event.exported'"),
                      {"e": e["id"]}).scalar_one() == 1
    page = client.get(f"/v1/admin/events/{e['id']}/registrations", headers=staff).json()
    assert page["total"] == 2


def test_unpaid_job(client, db, make_event, make_member, signed_in):
    e = make_event(fee_member=10000, fee_public=10000)
    old = client.post(f"/v1/events/{e['slug']}/register", json={}, headers=make_member()["headers"]).json()
    fresh = client.post(f"/v1/events/{e['slug']}/register", json={}, headers=make_member()["headers"]).json()
    db.execute(text("UPDATE dcab.event_registrations SET created_at = now() - interval '25 hours' WHERE id = :r"),
               {"r": old["registration_id"]})
    counts = registration_service.cancel_unpaid(db)
    assert counts["registrations"] >= 1
    st = dict(db.execute(text("SELECT id::text, status FROM dcab.event_registrations WHERE id IN (:a, :b)"),
                         {"a": old["registration_id"], "b": fresh["registration_id"]}).all())
    assert st == {str(old["registration_id"]): "cancelled", str(fresh["registration_id"]): "pending_payment"}
    assert db.execute(text("SELECT status FROM dcab.invoices WHERE id = :i"), {"i": old["invoice_id"]}).scalar_one() \
        == "cancelled"


def test_overview_next_event(client, make_event, make_member):
    m = make_member()
    e = make_event(starts_in_hours=30)
    client.post(f"/v1/events/{e['slug']}/register", json={}, headers=m["headers"])
    nxt = client.get("/v1/me/member", headers=m["headers"]).json()["next_event"]
    assert nxt["slug"] == e["slug"] and nxt["status"] == "confirmed"
