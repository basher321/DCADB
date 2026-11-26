"""BE-08 publications and members-only PDFs (rolled back)."""
from conftest import make_pdf


def test_public_and_members_only_pdf(client, signed_in, make_media, make_member):
    _, _, h = signed_in("content_editor")
    for slug, access in (("test-pub-public", "public"), ("test-pub-members", "members_only")):
        pdf = make_media(make_pdf(), f"{slug}.pdf")
        pid = client.post("/v1/admin/publications", json={"slug": slug, "kind": "report", "title": slug,
                                                          "pdf_media_id": pdf["id"], "access": access}, headers=h).json()["id"]
        assert client.post(f"/v1/admin/publications/{pid}/publish", headers=h).json()["status"] == "published"
    r = client.get("/v1/publications/test-pub-public/pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF-")
    url = "/v1/publications/test-pub-members/pdf"
    assert client.get(url).json()["error"]["code"] == "sign_in_required"
    _, _, nonmember = signed_in("member")
    assert client.get(url, headers=nonmember).json()["error"]["code"] == "members_only"
    ok = client.get(url, headers=make_member()["headers"])
    assert ok.status_code == 200 and "private" in ok.headers["cache-control"]
    assert client.get(url, headers=h).status_code == 200
    listed = {p["slug"]: p for p in client.get("/v1/publications").json()}
    assert listed["test-pub-members"]["access"] == "members_only" and "storage_key" not in str(listed)
