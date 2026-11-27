"""BE-09 admin broadcasts (specs/backend/09_notifications_messages.md contract 4), on staging, rolled
back. Expected numbers come from the preview count, so the staging sample data does not change them."""
import secrets

from sqlalchemy import text

AUDIENCE = "division:sylhet"


def test_preview_and_wrong_confirm_count(client, db, signed_in, make_member):
    _, _, h = signed_in("admin")
    n = client.post("/v1/admin/broadcasts/preview", json={"audience": AUDIENCE}, headers=h).json()["count"]
    direct = db.execute(text("""SELECT count(DISTINCT m.user_id) FROM dcab.members m
                                WHERE m.status = 'active' AND m.division = 'sylhet'""")).scalar_one()
    assert n == direct
    r = client.post("/v1/admin/broadcasts", json={"audience": AUDIENCE, "title": "T", "confirm_count": n + 1},
                    headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "count_changed"
    assert client.post("/v1/admin/broadcasts/preview", json={"audience": "planet:mars"}, headers=h).status_code == 422
    _, _, member = signed_in("member")
    assert client.post("/v1/admin/broadcasts/preview", json={"audience": AUDIENCE}, headers=member).status_code == 403


def test_send_with_email_then_too_soon(client, db, signed_in, make_member):
    m = make_member()
    db.execute(text("UPDATE dcab.members SET division = 'sylhet' WHERE id = :i"), {"i": m["member_id"]})
    _, _, h = signed_in("admin")
    n = client.post("/v1/admin/broadcasts/preview", json={"audience": AUDIENCE}, headers=h).json()["count"]
    assert n >= 1
    title = f"Test announcement {secrets.token_hex(4)}"
    r = client.post("/v1/admin/broadcasts", headers=h,
                    json={"audience": AUDIENCE, "title": title, "body": "Body text", "also_email": True,
                          "confirm_count": n})
    assert r.status_code == 201 and r.json()["count"] == n
    bid = r.json()["broadcast_id"]
    notes = db.execute(text("SELECT count(*) FROM dcab.notifications WHERE title = :t AND kind = 'general'"),
                       {"t": title}).scalar_one()
    assert notes == n
    mails = db.execute(text("""SELECT count(*), count(DISTINCT payload->>'dedupe_key'),
                                      bool_and(NOT is_mandatory), bool_and(template = 'broadcast.general'),
                                      bool_and(payload->>'dedupe_key' = 'broadcast:' || :b || ':' || user_id::text)
                               FROM dcab.outbound_messages WHERE subject = :t"""), {"t": title, "b": bid}).one()
    assert tuple(mails) == (n, n, True, True, True)
    audit = db.execute(text("SELECT details FROM dcab.audit_logs WHERE id = :b"), {"b": bid}).scalar_one()
    assert audit["count"] == n and audit["audience"] == AUDIENCE and audit["title"] == title
    again = client.post("/v1/admin/broadcasts", headers=h,
                        json={"audience": AUDIENCE, "title": "Second", "confirm_count": n})
    assert again.status_code == 409 and again.json()["error"]["code"] == "too_soon"


def test_send_without_email_queues_nothing(client, db, signed_in, make_member):
    m = make_member()
    db.execute(text("UPDATE dcab.members SET division = 'sylhet' WHERE id = :i"), {"i": m["member_id"]})
    _, _, h = signed_in("admin")
    n = client.post("/v1/admin/broadcasts/preview", json={"audience": AUDIENCE}, headers=h).json()["count"]
    title = f"Portal only {secrets.token_hex(4)}"
    r = client.post("/v1/admin/broadcasts", headers=h, json={"audience": AUDIENCE, "title": title, "confirm_count": n})
    assert r.status_code == 201
    assert db.execute(text("SELECT count(*) FROM dcab.notifications WHERE title = :t"), {"t": title}).scalar_one() == n
    assert db.execute(text("SELECT count(*) FROM dcab.outbound_messages WHERE subject = :t"),
                      {"t": title}).scalar_one() == 0
