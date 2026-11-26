"""BE-07 certificates: bulk issue, membership certificate, PDF, revoke (rolled back; files in tmp_path)."""
from sqlalchemy import text

from app.services import certificate_pdf


def test_bulk_issue_only_checked_in_and_idempotent(client, db, make_event, make_member, signed_in):
    _, _, staff = signed_in("content_editor")
    e = make_event()
    a, b = make_member(), make_member()
    ta = client.post(f"/v1/events/{e['slug']}/register", json={}, headers=a["headers"]).json()["ticket_code"]
    client.post(f"/v1/events/{e['slug']}/register", json={}, headers=b["headers"])
    g = client.post(f"/v1/events/{e['slug']}/register", json={"guest_name": "Guest One",
                                                               "guest_email": "g-cert@test.invalid"}).json()
    for t in (ta, g["ticket_code"]):
        client.post(f"/v1/admin/events/{e['id']}/check-in", json={"ticket_code": t}, headers=staff)
    r = client.post(f"/v1/admin/events/{e['id']}/certificates/issue", headers=staff)
    assert r.json() == {"issued": 1, "already_had": 0, "not_eligible": 1}
    r = client.post(f"/v1/admin/events/{e['id']}/certificates/issue", headers=staff)
    assert r.json() == {"issued": 0, "already_had": 1, "not_eligible": 1}
    certs = client.get("/v1/me/certificates", headers=a["headers"]).json()
    assert len(certs) == 1 and certs[0]["kind"] == "event_attendance"
    assert client.get("/v1/me/certificates", headers=b["headers"]).json() == []


def test_membership_certificate_and_pdf(client, db, make_member, signed_in, monkeypatch, _temporary_storage):
    m = make_member()
    first = client.post("/v1/me/certificates/membership", headers=m["headers"])
    assert first.status_code == 200 and first.json()["kind"] == "membership"
    assert client.post("/v1/me/certificates/membership", headers=m["headers"]).json()["id"] == first.json()["id"]
    _, _, nonmember = signed_in("member")
    assert client.post("/v1/me/certificates/membership", headers=nonmember).json()["error"]["code"] == "not_a_member"

    url = f"/v1/me/certificates/{first.json()['certificate_no']}.pdf"
    r = client.get(url, headers=m["headers"])
    assert r.status_code == 200 and r.content.startswith(b"%PDF-")
    key = db.execute(text("SELECT pdf_storage_key FROM dcab.certificates WHERE id = :c"),
                     {"c": first.json()["id"]}).scalar_one()
    assert key and (_temporary_storage / key).is_file()
    monkeypatch.setattr(certificate_pdf, "build", lambda c: (_ for _ in ()).throw(AssertionError("regenerated")))
    assert client.get(url, headers=m["headers"]).content == r.content
    assert client.get(url, headers=nonmember).status_code == 404


def test_revoke(client, db, make_member, signed_in):
    m = make_member()
    cert = client.post("/v1/me/certificates/membership", headers=m["headers"]).json()
    _, _, editor = signed_in("content_editor")
    _, _, admin = signed_in("admin")
    body = {"reason": "Issued to the wrong person"}
    assert client.post(f"/v1/admin/certificates/{cert['id']}/revoke", json=body, headers=editor).status_code == 403
    assert client.post(f"/v1/admin/certificates/{cert['id']}/revoke", json=body, headers=admin).status_code == 200
    code = cert["verify_url"].rsplit("/", 1)[1]
    assert client.get(f"/v1/certificates/verify/{code}").json()["is_valid"] is False
    pdf = client.get(f"/v1/me/certificates/{cert['certificate_no']}.pdf", headers=m["headers"])
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :c AND action = "
                           "'certificate.revoked'"), {"c": cert["id"]}).scalar_one() == 1
