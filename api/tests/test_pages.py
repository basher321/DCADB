"""BE-08 pages with undo (rolled back)."""
from sqlalchemy import text


def test_pages_revisions_restore_public(client, db, signed_in):
    _, _, h = signed_in("content_editor")
    r = client.post("/v1/admin/pages", json={"slug": "test-page-x", "title": "Test page",
                                             "body_markdown": "First text"}, headers=h)
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    client.patch(f"/v1/admin/pages/{pid}", json={"body_markdown": "Second text"}, headers=h)
    client.patch(f"/v1/admin/pages/{pid}", json={"body_markdown": "Third text <script>x</script>"}, headers=h)
    revs = client.get(f"/v1/admin/pages/{pid}/revisions", headers=h).json()
    assert [r["revision_no"] for r in revs] == [2, 1]
    one = client.get(f"/v1/admin/pages/{pid}/revisions/1", headers=h).json()
    assert one["body_markdown"] == "First text"
    r = client.post(f"/v1/admin/pages/{pid}/revisions/1/restore", headers=h)
    assert r.status_code == 200 and r.json()["body_markdown"] == "First text"
    revs = client.get(f"/v1/admin/pages/{pid}/revisions", headers=h).json()
    assert revs[0]["revision_no"] == 3
    assert client.get(f"/v1/admin/pages/{pid}/revisions/3", headers=h).json()["body_markdown"].startswith("Third text")

    assert client.get("/v1/pages/test-page-x").status_code == 404  # draft
    client.post(f"/v1/admin/pages/{pid}/publish", headers=h)
    pub = client.get("/v1/pages/test-page-x")
    assert pub.status_code == 200 and pub.json()["body_html"] == "<p>First text</p>\n"
    assert "body_markdown" not in pub.text and "updated_by" not in pub.text
    assert pub.headers["cache-control"] == "public, max-age=60"
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :p AND action LIKE 'content.page_%'"),
                      {"p": pid}).scalar_one() == 5  # created, updated x2, restored, published


def test_member_cannot_use_admin(client, signed_in):
    _, _, m = signed_in("member")
    assert client.get("/v1/admin/pages", headers=m).status_code == 403
    assert client.post("/v1/admin/pages", json={"slug": "abc", "title": "Abc"}, headers=m).status_code == 403


def test_about_page_public(client):
    r = client.get("/v1/pages/about")
    assert r.status_code == 200 and "<h2>Vision</h2>" in r.json()["body_html"]
