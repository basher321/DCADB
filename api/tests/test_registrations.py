"""BE-07 registrations, payment hand-off, cancel rules and the online link (rolled back)."""
from sqlalchemy import text

from app.services import payment_service


def reg(client, e, h=None, **body):
    return client.post(f"/v1/events/{e['slug']}/register", json=body, headers=h or {})


def test_prices_and_members_only(client, db, make_event, make_member, signed_in):
    e = make_event(fee_member=50000, fee_public=100000)
    m = make_member()
    r = reg(client, e, m["headers"])
    assert r.status_code == 201 and r.json()["fee_poisha"] == 50000 and r.json()["status"] == "pending_payment"
    inv = db.execute(text("SELECT purpose, total_poisha, event_registration_id FROM dcab.invoices WHERE id = :i"),
                     {"i": r.json()["invoice_id"]}).one()
    assert inv.purpose == "event_fee" and inv.total_poisha == 50000
    _, _, h = signed_in("member")
    assert reg(client, e, h).json()["fee_poisha"] == 100000
    mo = make_event(audience="members_only")
    r = reg(client, mo, h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "members_only"
    assert reg(client, mo, make_member()["headers"]).status_code == 201


def test_free_confirmed_and_paid_posting_confirms(client, db, make_event, make_member, signed_in):
    free = make_event()
    m = make_member()
    r = reg(client, free, m["headers"])
    assert r.json()["status"] == "confirmed"
    assert db.execute(text("SELECT is_mandatory FROM dcab.outbound_messages WHERE user_id = :u AND template = "
                           "'event.registration_confirmed'"), {"u": m["user_id"]}).scalar_one() is True
    assert reg(client, free, m["headers"]).json()["error"]["code"] == "already_registered"

    paid = make_event(fee_member=30000, fee_public=30000)
    out = reg(client, paid, m["headers"]).json()
    fid, _, _ = signed_in("finance")
    pid = db.execute(text("INSERT INTO dcab.payments (invoice_id, method, amount_poisha, note) "
                          "VALUES (:i, 'cash', 30000, 'test') RETURNING id"), {"i": out["invoice_id"]}).scalar_one()
    payment_service.post(db, pid, verified_by=fid)
    st = db.execute(text("SELECT status, confirmed_at FROM dcab.event_registrations WHERE id = :r"),
                    {"r": out["registration_id"]}).one()
    assert st.status == "confirmed" and st.confirmed_at is not None


def test_capacity_and_waitlist(client, make_event, make_member):
    e = make_event(capacity=1)
    assert reg(client, e, make_member()["headers"]).json()["status"] == "confirmed"
    second = make_member()
    r = reg(client, e, second["headers"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "event_full"
    r = reg(client, e, second["headers"], join_waitlist=True)
    assert r.status_code == 201 and r.json()["status"] == "waitlisted"


def test_guests(client, db, make_event):
    free = make_event()
    r = reg(client, free, guest_name="Guest Person", guest_email="guest1@test.invalid")
    assert r.status_code == 201 and r.json()["status"] == "confirmed"
    assert db.execute(text("SELECT count(*) FROM dcab.outbound_messages WHERE to_address = 'guest1@test.invalid'"))\
        .scalar_one() == 1
    paid = make_event(fee_member=0, fee_public=20000)
    r = reg(client, paid, guest_name="Guest Person", guest_email="guest2@test.invalid")
    assert r.status_code == 401 and r.json()["error"]["code"] == "sign_in_required"
    mo = make_event(audience="members_only")
    assert reg(client, mo, guest_name="G P", guest_email="g3@test.invalid").status_code == 401


def test_cancel_rules(client, db, make_event, make_member, signed_in):
    m = make_member()
    free = make_event()
    rid = reg(client, free, m["headers"]).json()["registration_id"]
    assert client.post(f"/v1/me/events/registrations/{rid}/cancel", headers=m["headers"]).status_code == 200

    soon = make_event(fee_member=10000, fee_public=10000, starts_in_hours=47)
    out = reg(client, soon, m["headers"]).json()
    fid, _, _ = signed_in("finance")
    pid = db.execute(text("INSERT INTO dcab.payments (invoice_id, method, amount_poisha, note) "
                          "VALUES (:i, 'cash', 10000, 'test') RETURNING id"), {"i": out["invoice_id"]}).scalar_one()
    payment_service.post(db, pid, verified_by=fid)
    r = client.post(f"/v1/me/events/registrations/{out['registration_id']}/cancel", headers=m["headers"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "too_late_to_cancel"

    later = make_event(fee_member=10000, fee_public=10000, starts_in_hours=100)
    out2 = reg(client, later, m["headers"]).json()
    pid2 = db.execute(text("INSERT INTO dcab.payments (invoice_id, method, amount_poisha, note) "
                           "VALUES (:i, 'cash', 10000, 'test') RETURNING id"), {"i": out2["invoice_id"]}).scalar_one()
    payment_service.post(db, pid2, verified_by=fid)
    r = client.post(f"/v1/me/events/registrations/{out2['registration_id']}/cancel", headers=m["headers"])
    assert r.status_code == 200
    assert db.execute(text("SELECT count(*) FROM dcab.notifications WHERE user_id = :f AND title = :t"),
                      {"f": fid, "t": f"Refund requested: {out2['ticket_code']}"}).scalar_one() == 1

    pending = make_event(fee_member=10000, fee_public=10000)
    out3 = reg(client, pending, m["headers"]).json()
    client.post(f"/v1/me/events/registrations/{out3['registration_id']}/cancel", headers=m["headers"])
    assert db.execute(text("SELECT status FROM dcab.invoices WHERE id = :i"), {"i": out3["invoice_id"]})\
        .scalar_one() == "cancelled"


def test_online_link_only_for_confirmed_before_end(client, db, make_event, make_member):
    m = make_member()
    online = make_event(mode="online")
    reg(client, online, m["headers"])
    paid = make_event(mode="online", fee_member=5000, fee_public=5000)
    reg(client, paid, m["headers"])
    mine = {x["event"]["slug"]: x for x in client.get("/v1/me/events", headers=m["headers"]).json()}
    assert mine[online["slug"]]["online_url"] == "https://meet.example/secret-room"
    assert mine[online["slug"]]["ticket_qr_svg"].startswith("<svg")
    assert mine[paid["slug"]]["online_url"] is None and mine[paid["slug"]]["invoice"]["status"] == "open"
    db.execute(text("UPDATE dcab.events SET starts_at = now() - interval '5 hours', ends_at = now() - interval '1 hour' "
                    "WHERE id = :e"), {"e": online["id"]})
    past = {x["event"]["slug"]: x for x in client.get("/v1/me/events", params={"when": "past"},
                                                      headers=m["headers"]).json()}
    assert past[online["slug"]]["online_url"] is None
