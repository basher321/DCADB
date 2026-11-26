"""BE-08 partners and partner organizations (rolled back)."""
from sqlalchemy import text


def test_partners_crud_and_order(client, db, signed_in, make_media):
    _, _, h = signed_in("content_editor")
    db.execute(text("UPDATE dcab.partners SET is_active = false"))
    ids = [client.post("/v1/admin/partners", json={"name": f"Test Partner {i}", "tier": "sponsor",
                                                   "logo_media_id": make_media()["id"]}, headers=h).json()["id"]
           for i in range(3)]
    r = client.patch("/v1/admin/partners/order", json={"ids": ids[::-1]}, headers=h)
    assert r.status_code == 200
    assert [p["name"] for p in client.get("/v1/partners").json()] == ["Test Partner 2", "Test Partner 1",
                                                                     "Test Partner 0"]
    assert client.patch("/v1/admin/partners/order", json={"ids": ids[:1]}, headers=h).status_code == 422
    r = client.patch(f"/v1/admin/partners/{ids[0]}", json={"website_url": "https://example.org"}, headers=h)
    assert r.json()["website_url"] == "https://example.org"
    assert "logo_storage_key" not in client.get("/v1/partners").text


def test_partner_organizations(client, signed_in):
    _, _, h = signed_in("content_editor")
    orgs = {o["slug"]: o for o in client.get("/v1/admin/partner-organizations", headers=h).json()}
    cab = orgs["cab"]
    facts = [{"label": f"L{i}", "value": f"V{i}"} for i in range(12)]
    r = client.patch(f"/v1/admin/partner-organizations/{cab['id']}", json={"facts": facts}, headers=h)
    assert r.status_code == 200 and len(r.json()["facts"]) == 12
    too_many = facts + [{"label": "x", "value": "y"}]
    assert client.patch(f"/v1/admin/partner-organizations/{cab['id']}", json={"facts": too_many},
                        headers=h).status_code == 422
    pub = client.get("/v1/partner-organizations/cab")
    assert pub.status_code == 200 and pub.json()["facts"][0] == {"label": "L0", "value": "V0"}
