"""BE-08 hero slides and gallery (rolled back)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import text


def test_slide_order_and_visibility(client, db, signed_in, make_media):
    _, _, h = signed_in("content_editor")
    db.execute(text("UPDATE dcab.hero_slides SET is_active = false"))  # sample slides, inside this transaction
    ids = []
    for i in range(3):
        m = make_media()
        ids.append(client.post("/v1/admin/hero-slides", json={"media_id": m["id"], "alt_text": f"Slide {i}"},
                               headers=h).json()["id"])
    order = [ids[2], ids[0], ids[1]]
    r = client.patch("/v1/admin/hero-slides/order", json={"ids": order}, headers=h)
    assert r.status_code == 200
    got = {s["id"]: s["display_order"] for s in r.json() if s["is_active"]}
    assert [got[i] for i in order] == [10, 20, 30]
    assert client.patch("/v1/admin/hero-slides/order", json={"ids": order[:2]}, headers=h).status_code == 422
    public = client.get("/v1/hero-slides").json()
    assert [s["alt_text"] for s in public] == ["Slide 2", "Slide 0", "Slide 1"]
    client.patch(f"/v1/admin/hero-slides/{ids[0]}", json={"is_active": False}, headers=h)
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    longer_past = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    client.patch(f"/v1/admin/hero-slides/{ids[1]}", json={"starts_at": longer_past, "ends_at": past}, headers=h)
    assert [s["alt_text"] for s in client.get("/v1/hero-slides").json()] == ["Slide 2"]


def test_gallery(client, signed_in, make_media):
    _, _, h = signed_in("content_editor")
    m = make_media()
    r = client.post("/v1/admin/gallery", json={"category": "photos", "title": "Test photo ZQX", "media_id": m["id"],
                                               "publish": True}, headers=h)
    assert r.status_code == 201 and r.json()["status"] == "published"
    items = client.get("/v1/gallery", params={"category": "photos"}).json()
    mine = [i for i in items if i["title"] == "Test photo ZQX"]
    assert mine and mine[0]["media_url"] == f"/v1/media/{m['id']}"
    client.patch(f"/v1/admin/gallery/{r.json()['id']}", json={"status": "archived"}, headers=h)
    assert not [i for i in client.get("/v1/gallery").json() if i["title"] == "Test photo ZQX"]
