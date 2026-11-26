"""BE-04 applicant routes (specs/backend/04_applications.md), rolled back; files in tmp_path."""
import re

from sqlalchemy import text

from conftest import make_image, make_pdf

BASE = {"full_name": "Test Applicant", "city": "Dhaka", "division": "dhaka"}


def fee(db, code):
    return db.execute(text("SELECT fee_poisha FROM dcab.membership_categories WHERE code = :c"), {"c": code}).scalar_one()


def create(client, h, code="general", **extra):
    r = client.post("/v1/applications", json={"category_code": code, **BASE, **extra}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def upload(client, h, app_id, kind, data=None, name="file.pdf", ctype="application/pdf"):
    return client.post(f"/v1/applications/{app_id}/documents", data={"doc_type": kind},
                       files={"file": (name, data if data is not None else make_pdf(), ctype)}, headers=h)


def complete(client, h, app_id, *kinds):
    for kind in ("national_id", "photo") + kinds:
        data, name, ctype = ((make_image(), "me.jpg", "image/jpeg") if kind == "photo" else (make_pdf(), "d.pdf",
                                                                                             "application/pdf"))
        assert upload(client, h, app_id, kind, data, name, ctype).status_code == 201


def test_create_draft_and_one_open_application(client, db, applicant):
    uid, h = applicant
    a = create(client, h)
    assert re.fullmatch(r"APP-\d{4}-\d{5}", a["application_no"]) and a["status"] == "draft"
    assert a["fee_poisha"] == fee(db, "general") and a["documents"] == [] and a["invoice"] is None
    r = client.post("/v1/applications", json={"category_code": "student", **BASE}, headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "application_exists"
    assert r.json()["error"]["details"]["id"] == a["id"]
    assert client.get("/v1/applications/mine", headers=h).json()["id"] == a["id"]
    audit = db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :a AND action = "
                            "'application.created'"), {"a": a["id"]}).scalar_one()
    assert audit == 1


def test_invalid_or_inactive_category(client, db, applicant):
    _, h = applicant
    r = client.post("/v1/applications", json={"category_code": "gold", **BASE}, headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_category"
    db.execute(text("UPDATE dcab.membership_categories SET is_active = false WHERE code = 'general'"))
    assert client.post("/v1/applications", json={"category_code": "general", **BASE}, headers=h).status_code == 422
    assert client.post("/v1/applications", json={"category_code": "general", "extra": 1, **BASE},
                       headers=h).status_code == 422
    assert client.get("/v1/applications/mine", headers=h).status_code == 404


def test_edit_upload_remove(client, db, applicant, _temporary_storage):
    _, h = applicant
    a = create(client, h)
    r = client.patch(f"/v1/applications/{a['id']}", json={"profession": "Engineer", "category_code": "student"},
                     headers=h)
    assert r.status_code == 200 and r.json()["profession"] == "Engineer" and r.json()["category_code"] == "student"
    assert r.json()["fee_poisha"] == fee(db, "student")

    up = upload(client, h, a["id"], "national_id", name="my-secret-name.pdf")
    assert up.status_code == 201, up.text
    doc = up.json()
    assert doc["kind"] == "national_id" and doc["status"] == "uploaded" and "storage_key" not in doc
    key = db.execute(text("SELECT storage_key FROM dcab.application_documents WHERE id = :d"),
                     {"d": doc["id"]}).scalar_one()
    assert "secret" not in key and key.startswith(f"private/applications/{a['id']}/")
    assert (_temporary_storage / key).is_file()

    bad = upload(client, h, a["id"], "photo", b"MZ\x90\x00" + b"\x00" * 100, "photo.pdf")
    assert bad.status_code == 415 and bad.json()["error"]["code"] == "unsupported_file"
    assert upload(client, h, a["id"], "selfie").status_code == 422

    r = client.post(f"/v1/applications/{a['id']}/documents/{doc['id']}/remove", headers=h)
    assert r.status_code == 200
    assert client.get("/v1/applications/mine", headers=h).json()["documents"] == []
    assert db.execute(text("SELECT status FROM dcab.application_documents WHERE id = :d"),
                      {"d": doc["id"]}).scalar_one() == "replaced"
    assert (_temporary_storage / key).is_file()  # nothing is deleted


def test_submit_not_eligible_then_eligible_general(client, db, applicant):
    uid, h = applicant
    a = create(client, h)
    upload(client, h, a["id"], "national_id")
    r = client.post(f"/v1/applications/{a['id']}/submit", headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "not_eligible"
    assert "Upload a recent photo of yourself." in r.json()["error"]["details"]["missing"]
    row = db.execute(text("SELECT status, eligibility_result FROM dcab.membership_applications WHERE id = :a"),
                     {"a": a["id"]}).one()
    assert tuple(row) == ("eligibility_failed", "not_eligible")

    upload(client, h, a["id"], "photo", make_image(), "me.jpg", "image/jpeg")
    r = client.post(f"/v1/applications/{a['id']}/submit", headers=h)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "payment_pending" and out["eligibility_result"] == "eligible" and out["submitted_at"]
    assert out["invoice"]["status"] == "open" and out["invoice"]["total_poisha"] == fee(db, "general") == 100000
    assert re.fullmatch(r"INV-\d{4}-\d{5,}", out["invoice"]["invoice_no"])
    n = db.execute(text("SELECT count(*) FROM dcab.notifications WHERE user_id = :u"), {"u": uid}).scalar_one()
    m = db.execute(text("SELECT count(*) FROM dcab.outbound_messages WHERE user_id = :u AND template = "
                        "'application.submitted'"), {"u": uid}).scalar_one()
    assert n == 2 and m == 1  # not-eligible notice + submitted

    r = client.patch(f"/v1/applications/{a['id']}", json={"city": "Khulna"}, headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_editable"


def test_student_fee_and_life_needs_ten_years(client, db, signed_in):
    _, _, h = signed_in("member")
    s = create(client, h, "student")
    complete(client, h, s["id"], "student_id")
    r = client.post(f"/v1/applications/{s['id']}/submit", headers=h)
    assert r.status_code == 200 and r.json()["invoice"]["total_poisha"] == fee(db, "student") == 50000

    _, _, h2 = signed_in("member")
    life = create(client, h2, "life", profession="Engineer", organization="Example Ltd", experience_years=8)
    complete(client, h2, life["id"], "employment_proof")
    r = client.post(f"/v1/applications/{life['id']}/submit", headers=h2)
    assert r.status_code == 422
    assert r.json()["error"]["details"]["missing"] == ["Life membership needs at least 10 years of experience."]


def test_other_users_application_is_404(client, signed_in):
    _, _, h1 = signed_in("member")
    _, _, h2 = signed_in("member")
    a = create(client, h1)
    for method, path, kw in [("patch", f"/v1/applications/{a['id']}", {"json": {"city": "X"}}),
                             ("post", f"/v1/applications/{a['id']}/submit", {}),
                             ("post", f"/v1/applications/{a['id']}/withdraw", {}),
                             ("post", f"/v1/applications/{a['id']}/documents",
                              {"data": {"doc_type": "photo"}, "files": {"file": ("a.pdf", make_pdf(), "x")}})]:
        r = client.request(method, path, headers=h2, **kw)
        assert r.status_code == 404 and r.json()["error"]["code"] == "not_found", path
    assert client.get("/v1/applications/mine", headers=h2).status_code == 404
    assert client.post("/v1/applications", json={"category_code": "general", **BASE}).status_code == 401


def test_withdraw_cancels_the_invoice(client, db, applicant):
    _, h = applicant
    a = create(client, h)
    complete(client, h, a["id"])
    client.post(f"/v1/applications/{a['id']}/submit", headers=h)
    r = client.post(f"/v1/applications/{a['id']}/withdraw", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "withdrawn" and r.json()["invoice"] is None
    inv = db.execute(text("SELECT status, cancel_reason FROM dcab.invoices WHERE application_id = :a"),
                     {"a": a["id"]}).one()
    assert tuple(inv) == ("cancelled", "withdrawn")
    assert client.post(f"/v1/applications/{a['id']}/withdraw", headers=h).status_code == 409
    assert create(client, h)["status"] == "draft"  # a new application is allowed now
