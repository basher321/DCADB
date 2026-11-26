"""BE-04 admin application routes (specs/backend/04_applications.md), rolled back."""
import uuid

from sqlalchemy import text

from test_applications_applicant import complete, create

NOTE = {"note": "Please upload a clearer national ID."}


def submitted(client, signed_in, code="general"):
    uid, _, h = signed_in("member")
    a = create(client, h, code)
    complete(client, h, a["id"])
    r = client.post(f"/v1/applications/{a['id']}/submit", headers=h)
    assert r.status_code == 200, r.text
    return uid, h, r.json()


def test_member_and_finance_get_403(client, signed_in):
    some = uuid.uuid4()
    calls = [("get", "/v1/admin/applications", None), ("get", f"/v1/admin/applications/{some}", None),
             ("post", f"/v1/admin/applications/{some}/documents/{some}/review", {"status": "accepted"}),
             ("post", f"/v1/admin/applications/{some}/request-correction", NOTE),
             ("post", f"/v1/admin/applications/{some}/reject", NOTE),
             ("post", f"/v1/admin/applications/{some}/approve", {})]
    for role in ("member", "finance"):
        _, _, h = signed_in(role)
        for method, path, body in calls:
            r = client.request(method, path, json=body, headers=h)
            assert r.status_code == 403, (role, path)


def test_queue_lists_submitted_in_order(client, db, signed_in):
    _, _, admin_h = signed_in("admin")
    apps = [submitted(client, signed_in)[2] for _ in range(2)]
    r = client.get("/v1/admin/applications", params={"q": "Test Applicant", "limit": 100}, headers=admin_h)
    assert r.status_code == 200
    items = r.json()["items"]
    ours = [i for i in items if i["id"] in {a["id"] for a in apps}]
    assert len(ours) == 2 and all(i["status"] == "payment_pending" for i in ours)
    assert all(i["documents"] == "0 of 2" and i["payment"] == "Payment pending" for i in ours)
    keys = [(i["submitted_at"], i["id"]) for i in items]
    assert keys == sorted(keys)
    one = client.get("/v1/admin/applications", params={"q": apps[0]["application_no"]}, headers=admin_h).json()
    assert [i["id"] for i in one["items"]] == [apps[0]["id"]]
    detail = client.get(f"/v1/admin/applications/{apps[0]['id']}", headers=admin_h)
    assert detail.status_code == 200 and detail.json()["applicant_email"].endswith("@test.invalid")


def test_document_review_and_correction(client, db, signed_in):
    _, _, admin_h = signed_in("admin")
    uid, h, a = submitted(client, signed_in)
    doc = a["documents"][0]
    url = f"/v1/admin/applications/{a['id']}/documents/{doc['id']}/review"
    r = client.post(url, json={"status": "rejected"}, headers=admin_h)
    assert r.status_code == 422
    r = client.post(url, json={"status": "rejected", "note": "Too blurry"}, headers=admin_h)
    assert r.status_code == 200
    d = next(x for x in r.json()["documents"] if x["id"] == doc["id"])
    assert d["status"] == "rejected" and d["review_note"] == "Too blurry"

    r = client.post(f"/v1/admin/applications/{a['id']}/request-correction", json=NOTE, headers=admin_h)
    assert r.status_code == 200 and r.json()["status"] == "correction_requested"
    assert r.json()["correction_note"] == NOTE["note"] and r.json()["invoice"]["status"] == "open"
    assert client.patch(f"/v1/applications/{a['id']}", json={"city": "Sylhet"}, headers=h).status_code == 200
    assert db.execute(text("SELECT count(*) FROM dcab.outbound_messages WHERE user_id = :u AND template = "
                           "'application.correction_requested'"), {"u": uid}).scalar_one() == 1


def test_reject_cancels_open_invoice(client, db, signed_in):
    aid, _, admin_h = signed_in("admin")
    uid, _, a = submitted(client, signed_in)
    assert client.post(f"/v1/admin/applications/{a['id']}/reject", json={"note": ""}, headers=admin_h)\
        .status_code == 422
    r = client.post(f"/v1/admin/applications/{a['id']}/reject", json=NOTE, headers=admin_h)
    assert r.status_code == 200 and r.json()["status"] == "rejected" and r.json()["decision_note"] == NOTE["note"]
    inv = db.execute(text("SELECT status, cancel_reason FROM dcab.invoices WHERE application_id = :a"),
                     {"a": a["id"]}).one()
    assert tuple(inv) == ("cancelled", "application rejected")
    audit = db.execute(text("SELECT actor_user_id FROM dcab.audit_logs WHERE entity_id = :a AND action = "
                            "'application.rejected'"), {"a": a["id"]}).scalar_one()
    assert str(audit) == aid
    assert client.post(f"/v1/admin/applications/{a['id']}/reject", json=NOTE, headers=admin_h).status_code == 409
