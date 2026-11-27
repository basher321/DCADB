"""Admin membership types and fees (/v1/admin/membership-categories)."""
from sqlalchemy import text


def test_admin_adds_and_edits_a_membership_type(client, db, signed_in):
    _, _, h = signed_in("admin")
    rows = client.get("/v1/admin/membership-categories", headers=h)
    assert rows.status_code == 200 and all("fee_display" in r for r in rows.json())
    r = client.post("/v1/admin/membership-categories", headers=h, json={
        "code": "corporate_test", "name": "Corporate Test", "fee_poisha": 1500000, "billing_period": "annual",
        "benefits": ["Logo on website", " "], "required_document_kinds": ["trade_license"],
        "applicant_type": "organization", "sort_order": 9})
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["validity_months"] == 12 and c["benefits"] == ["Logo on website"] and c["fee_display"]
    public = client.get("/v1/membership/categories").json()
    assert any(x["code"] == "corporate_test" and x["fee_poisha"] == 1500000 for x in public)

    r = client.patch(f"/v1/admin/membership-categories/{c['id']}", headers=h,
                     json={"fee_poisha": 1800000, "billing_period": "one_time", "is_active": False})
    assert r.status_code == 200, r.text
    assert r.json()["validity_months"] is None and r.json()["fee_poisha"] == 1800000
    assert not any(x["code"] == "corporate_test" for x in client.get("/v1/membership/categories").json())
    audit = db.execute(text("""SELECT action, details FROM dcab.audit_logs WHERE entity_id = :i ORDER BY occurred_at"""),
                       {"i": c["id"]}).all()
    assert [a.action for a in audit] == ["membership.category_created", "membership.category_updated"]
    assert audit[1].details["fee_from"] == 1500000 and audit[1].details["fee_to"] == 1800000

    dup = client.post("/v1/admin/membership-categories", headers=h,
                      json={"code": "corporate_test", "name": "Other", "fee_poisha": 1, "billing_period": "annual"})
    assert dup.status_code == 409


def test_only_admins_change_membership_types(client, signed_in):
    for role in ("member", "content_editor", "finance"):
        _, _, h = signed_in(role)
        assert client.get("/v1/admin/membership-categories", headers=h).status_code == 403
        assert client.post("/v1/admin/membership-categories", headers=h, json={
            "code": "nope_x", "name": "Nope", "fee_poisha": 1, "billing_period": "annual"}).status_code == 403
