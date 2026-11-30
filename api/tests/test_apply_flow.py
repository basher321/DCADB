"""BE-15 apply flow (specs/backend/15_apply_flow.md), rolled back."""
from sqlalchemy import text

from test_applications_applicant import complete, create, upload
from conftest import make_image


def _docs(db, code, kinds):
    db.execute(text("UPDATE dcab.membership_categories SET required_document_kinds = CAST(:k AS text[]) WHERE code = :c"),
               {"k": kinds, "c": code})


def test_checklist_is_read_only_and_private(client, db, signed_in):
    _, _, h = signed_in("member")
    a = create(client, h)
    r = client.get(f"/v1/applications/{a['id']}/eligibility", headers=h)
    assert r.status_code == 200, r.text
    out = r.json()
    assert "Upload a recent photo of yourself." in out["missing"]
    req = db.execute(text("SELECT required_document_kinds FROM dcab.membership_categories WHERE code = 'general'")).scalar_one()
    assert out["required_documents"] == list(req)
    assert client.get("/v1/applications/mine", headers=h).json()["status"] == "draft"
    _, _, other = signed_in("member")
    assert client.get(f"/v1/applications/{a['id']}/eligibility", headers=other).status_code == 404


def test_admin_set_documents_decide_eligibility(client, db, signed_in):
    _docs(db, "general", ["photo", "trade_license"])
    _, _, h = signed_in("member")
    a = create(client, h)
    upload(client, h, a["id"], "photo", make_image(), "me.jpg", "image/jpeg")
    missing = client.get(f"/v1/applications/{a['id']}/eligibility", headers=h).json()["missing"]
    assert missing == ["Upload your trade licence."]  # national ID is not asked for by this type
    assert upload(client, h, a["id"], "trade_license").status_code == 201
    assert client.get(f"/v1/applications/{a['id']}/eligibility", headers=h).json()["missing"] == []
    r = client.post(f"/v1/applications/{a['id']}/submit", headers=h)
    assert r.status_code == 200, r.text


def test_failed_check_can_be_fixed_and_resubmitted(client, db, signed_in):
    _, _, h = signed_in("member")
    a = create(client, h)
    r = client.post(f"/v1/applications/{a['id']}/submit", headers=h)
    assert r.status_code == 422 and r.json()["error"]["details"]["missing"]
    assert client.get("/v1/applications/mine", headers=h).json()["status"] == "eligibility_failed"
    r = client.patch(f"/v1/applications/{a['id']}", json={"city": "Sylhet"}, headers=h)
    assert r.status_code == 200 and r.json()["city"] == "Sylhet"
    complete(client, h, a["id"])
    r = client.post(f"/v1/applications/{a['id']}/submit", headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["status"] in ("payment_pending", "under_review")


def test_public_categories_list_required_documents(client, db):
    rows = {c["code"]: c for c in client.get("/v1/membership/categories").json()}
    req = db.execute(text("SELECT required_document_kinds FROM dcab.membership_categories WHERE code = 'general'")).scalar_one()
    assert rows["general"]["required_document_kinds"] == list(req)
