"""BE-08 public caching and audit coverage (rolled back)."""
from sqlalchemy import text


def test_public_json_cache_headers(client):
    for path in ("/v1/pages/about", "/v1/posts", "/v1/latest-updates", "/v1/announcements", "/v1/hero-slides",
                 "/v1/gallery", "/v1/partners", "/v1/publications", "/v1/leadership", "/v1/committees",
                 "/v1/partner-organizations/cab"):
        r = client.get(path)
        assert r.status_code == 200, path
        assert r.headers["cache-control"] == "public, max-age=60", path
        assert "storage_key" not in r.text and "created_by" not in r.text and "uploaded_by" not in r.text, path


def test_one_audit_row_per_admin_change(client, db, signed_in, make_media):
    uid, _, h = signed_in("admin")
    before = db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE actor_user_id = :u"), {"u": uid}).scalar_one()
    client.post("/v1/admin/pages", json={"slug": "audit-page-x", "title": "Audit page"}, headers=h)
    pid = client.post("/v1/admin/posts", json={"slug": "audit-post-x", "kind": "news", "title": "Audit post"},
                      headers=h).json()["id"]
    client.post(f"/v1/admin/posts/{pid}/publish", json={}, headers=h)
    client.post("/v1/admin/partners", json={"name": "Audit Partner X", "tier": "media"}, headers=h)
    after = db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE actor_user_id = :u"), {"u": uid}).scalar_one()
    assert after - before == 4
