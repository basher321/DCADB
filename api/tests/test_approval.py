"""BE-04 approval, validity rule and document download (specs/backend/04_applications.md), rolled back."""
import re
from datetime import date

from sqlalchemy import text

from app.core.auth import CurrentUser
from app.core.numbers import dhaka_today
from app.services import approval_service
from test_applications_admin import submitted
from test_applications_applicant import complete, create


def pay(db, application_id, verifier_id):
    """Pays the fee invoice the only way the database allows: a posted payment (DB-05 trigger)."""
    inv = db.execute(text("SELECT id, total_poisha FROM dcab.invoices WHERE application_id = :a AND status = 'open'"),
                     {"a": application_id}).one()
    pid = db.execute(text("""INSERT INTO dcab.payments (invoice_id, method, amount_poisha)
                             VALUES (:i, 'cash', :t) RETURNING id"""), {"i": inv.id, "t": inv.total_poisha}).scalar_one()
    db.execute(text("""UPDATE dcab.payments SET status = 'posted', verified_by = :v, verified_at = now(),
                       posted_at = now() WHERE id = :p"""), {"v": verifier_id, "p": pid})
    assert approval_service.mark_application_paid(db, application_id) is True


def actor(uid):
    return CurrentUser(id=uid, email="admin@test.invalid", full_name="Test admin", phone=None, role="admin",
                       status="active", email_verified_at=None, session_id="x")


def test_not_ready_until_paid_then_approve(client, db, signed_in):
    aid, _, admin_h = signed_in("admin")
    uid, _, a = submitted(client, signed_in)
    r = client.post(f"/v1/admin/applications/{a['id']}/approve", json={}, headers=admin_h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_ready"

    pay(db, a["id"], aid)
    r = client.post(f"/v1/admin/applications/{a['id']}/approve", json={"note": "Welcome"}, headers=admin_h)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["application"]["status"] == "approved" and re.fullmatch(r"DCAB-\d{4}-\d{4,}", out["member"]["member_no"])
    m = db.execute(text("""SELECT m.status, m.valid_until, m.joined_on, m.display_name, c.verify_code, c.status AS card,
                                  p.period_start, p.period_end, p.status AS period, p.source, p.fee_poisha
                           FROM dcab.members m JOIN dcab.member_id_cards c ON c.member_id = m.id
                           JOIN dcab.membership_periods p ON p.member_id = m.id WHERE m.id = :m"""),
                   {"m": out["member"]["id"]}).mappings().one()
    today = dhaka_today()
    assert m["status"] == "active" and m["joined_on"] == today and m["display_name"] == "Test Applicant"
    assert m["valid_until"] == approval_service.valid_until_for("annual", today)
    assert re.fullmatch(r"[A-Z2-7]{22}", m["verify_code"]) and m["card"] == "active"
    assert (m["period_start"], m["period_end"], m["period"], m["source"]) == (today, m["valid_until"], "active",
                                                                              "application")
    assert m["fee_poisha"] == a["fee_poisha"]
    assert db.execute(text("SELECT role FROM dcab.users WHERE id = :u"), {"u": uid}).scalar_one() == "member"
    assert db.execute(text("SELECT count(*) FROM dcab.notifications WHERE user_id = :u AND kind = 'membership'"),
                      {"u": uid}).scalar_one() == 1
    body = db.execute(text("SELECT body FROM dcab.outbound_messages WHERE user_id = :u AND template = "
                           "'application.approved'"), {"u": uid}).scalar_one()
    assert out["member"]["member_no"] in body
    actions = db.execute(text("""SELECT action FROM dcab.audit_logs WHERE action IN ('application.approved',
                                 'member.created') AND (entity_id = :a OR entity_id = :m)"""),
                         {"a": a["id"], "m": out["member"]["id"]}).scalars().all()
    assert sorted(actions) == ["application.approved", "member.created"]

    again = client.post(f"/v1/admin/applications/{a['id']}/approve", json={}, headers=admin_h)
    assert again.status_code == 409 and again.json()["error"]["code"] == "not_ready"


def test_valid_until_rule():
    assert approval_service.valid_until_for("annual", date(2026, 3, 15)) == date(2026, 12, 31)
    assert approval_service.valid_until_for("annual", date(2026, 9, 30)) == date(2026, 12, 31)
    assert approval_service.valid_until_for("annual", date(2026, 10, 1)) == date(2027, 12, 31)
    assert approval_service.valid_until_for("annual", date(2026, 11, 20)) == date(2027, 12, 31)
    assert approval_service.valid_until_for("one_time", date(2026, 11, 20)) is None


def test_approval_on_march_and_november_dates(client, db, signed_in):
    aid, _, _ = signed_in("admin")
    for day, expected in ((date(2026, 3, 15), date(2026, 12, 31)), (date(2026, 11, 20), date(2027, 12, 31))):
        _, _, a = submitted(client, signed_in)
        pay(db, a["id"], aid)
        member_id, _ = approval_service.approve(db, actor=actor(aid), application_id=a["id"], note=None, ip=None,
                                                today=day)
        row = db.execute(text("""SELECT m.valid_until, p.period_end FROM dcab.members m
                                 JOIN dcab.membership_periods p ON p.member_id = m.id WHERE m.id = :m"""),
                         {"m": member_id}).one()
        assert tuple(row) == (expected, expected)


def test_life_member_has_no_end(client, db, signed_in):
    aid, _, admin_h = signed_in("admin")
    _, _, h = signed_in("member")
    a = create(client, h, "life", profession="Engineer", organization="Example Ltd", experience_years=12)
    complete(client, h, a["id"], "employment_proof")  # BE-15: the type's own document list
    assert client.post(f"/v1/applications/{a['id']}/submit", headers=h).status_code == 200
    pay(db, a["id"], aid)
    r = client.post(f"/v1/admin/applications/{a['id']}/approve", json={}, headers=admin_h)
    assert r.status_code == 200, r.text
    row = db.execute(text("""SELECT m.valid_until, p.period_end FROM dcab.members m
                             JOIN dcab.membership_periods p ON p.member_id = m.id WHERE m.id = :m"""),
                     {"m": r.json()["member"]["id"]}).one()
    assert tuple(row) == (None, None)


def test_document_download_owner_admin_only(client, signed_in):
    _, _, admin_h = signed_in("admin")
    _, h, a = submitted(client, signed_in)
    _, _, other_h = signed_in("member")
    doc = next(d for d in a["documents"] if d["kind"] == "national_id")  # the PDF (order ties are random)
    url = f"/v1/files/application-documents/{doc['id']}"
    r = client.get(url, headers=h)
    assert r.status_code == 200 and r.content.startswith(b"%PDF-")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"
    assert r.headers["content-disposition"].startswith("attachment")
    assert a["application_no"] in r.headers["content-disposition"]
    assert client.get(url, headers=other_h).status_code == 404
    assert client.get(url, headers=admin_h).status_code == 200
    assert client.get(url).status_code == 401
