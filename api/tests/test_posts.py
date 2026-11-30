"""BE-08 posts (rolled back)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import text


def make_post(client, h, slug, kind="news", **extra):
    r = client.post("/v1/admin/posts", json={"slug": slug, "kind": kind, "title": f"Post {slug}", **extra}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_schedule_pin_latest_urls(client, db, signed_in, make_media):
    _, _, h = signed_in("content_editor")
    later = make_post(client, h, "test-sched-post")
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    client.post(f"/v1/admin/posts/{later['id']}/publish", json={"published_at": tomorrow}, headers=h)
    assert client.get("/v1/posts/test-sched-post").status_code == 404

    db.execute(text("UPDATE dcab.posts SET is_pinned = false WHERE is_pinned"))  # sample posts, rolled back
    a = make_post(client, h, "test-notice-a", kind="notice")
    b = make_post(client, h, "test-notice-b", kind="announcement")
    for p in (a, b):
        client.post(f"/v1/admin/posts/{p['id']}/publish", json={}, headers=h)
    client.post(f"/v1/admin/posts/{a['id']}/pin", headers=h)
    ann = client.get("/v1/announcements").json()
    assert ann[0]["slug"] == "test-notice-a" and ann[0]["is_pinned"] is True

    r = client.post("/v1/admin/posts", json={"slug": "test-latest-x", "kind": "news", "title": "Latest",
                                             "show_in_latest_updates": True}, headers=h)
    assert r.status_code == 201, r.text  # DB-21: no poster needed; the website shows the DCAB logo
    assert r.json()["show_in_latest_updates"] is True
    poster = make_media()
    lp = make_post(client, h, "test-latest-y", show_in_latest_updates=True, poster_media_id=poster["id"],
                   body_markdown="Hello **world**")
    client.post(f"/v1/admin/posts/{lp['id']}/publish", json={}, headers=h)
    latest = client.get("/v1/latest-updates")
    assert latest.status_code == 200 and len(latest.json()) <= 4
    one = client.get("/v1/posts/test-latest-y").json()
    assert one["poster_url"] == f"/v1/media/{poster['id']}" and "<strong>world</strong>" in one["body_html"]
    key = db.execute(text("SELECT storage_key FROM dcab.media_assets WHERE id = :i"), {"i": poster["id"]}).scalar_one()
    for path in ("/v1/posts?limit=50", "/v1/posts/test-latest-y", "/v1/latest-updates", "/v1/announcements"):
        body = client.get(path).text
        assert key not in body and "storage_key" not in body and "author_id" not in body, path
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :p AND action = "
                           "'content.post_pinned'"), {"p": a["id"]}).scalar_one() == 1
