"""BE-08 media library (rolled back; files in tmp_path)."""
import io

from PIL import Image
from sqlalchemy import text

from conftest import make_image, make_mp4, make_pdf


def upload(client, h, data, name="f.bin", ctype="application/octet-stream"):
    return client.post("/v1/admin/media", files={"file": (name, data, ctype)}, data={"alt_text": "Alt"}, headers=h)


def test_kinds_and_limits(client, db, signed_in, _temporary_storage):
    _, _, h = signed_in("content_editor")
    r = upload(client, h, make_image("JPEG", gps=True), "me.jpg")
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["kind"] == "image" and (j["width_px"], j["height_px"]) == (64, 48) and j["url"] == f"/v1/media/{j['id']}"
    key = db.execute(text("SELECT storage_key FROM dcab.media_assets WHERE id = :i"), {"i": j["id"]}).scalar_one()
    assert key.startswith("public/media/") and "me.jpg" not in key
    with Image.open(_temporary_storage / key) as im:
        assert len(im.getexif()) == 0
    webp = io.BytesIO()
    Image.new("RGB", (20, 10), (1, 2, 3)).save(webp, "WEBP")
    assert upload(client, h, webp.getvalue(), "a.webp").json()["mime_type"] == "image/webp"
    gif = io.BytesIO()
    Image.new("RGB", (5, 5)).save(gif, "GIF")
    assert upload(client, h, gif.getvalue(), "a.gif").status_code == 415
    assert upload(client, h, b"this is just text, not a video" * 10, "fake.mp4").status_code == 415
    v = upload(client, h, make_mp4(), "clip.mp4")
    assert v.status_code == 201 and v.json()["kind"] == "video"
    assert upload(client, h, make_pdf(), "doc.pdf").json()["kind"] == "pdf"
    big_png = make_image("PNG", size=(1, 1)) + b"\x00" * (5 * 1024 * 1024 + 10)
    assert upload(client, h, big_png, "big.png").status_code in (413, 415)
    big_pdf = make_pdf() + b"0" * (25 * 1024 * 1024 + 10)
    r = upload(client, h, big_pdf, "big.pdf")
    assert r.status_code == 413 and r.json()["error"]["code"] == "file_too_large"
    _, _, member = signed_in("member")
    assert upload(client, member, make_image(), "x.jpg").status_code == 403


def test_range_and_archive(client, db, signed_in, make_media):
    _, _, h = signed_in("content_editor")
    data = make_mp4(5000)
    vid = make_media(data, "clip.mp4")
    r = client.get(f"/v1/media/{vid['id']}", headers={"Range": "bytes=1000-1999"})
    assert r.status_code == 206 and len(r.content) == 1000 and r.content == data[1000:2000]
    assert r.headers["content-range"] == f"bytes 1000-1999/{len(data)}"
    full = client.get(f"/v1/media/{vid['id']}")
    assert full.status_code == 200 and full.content == data and full.headers["cache-control"] == "public, max-age=86400"
    assert full.headers["x-content-type-options"] == "nosniff" and full.headers["etag"]

    img = make_media()
    slide = client.post("/v1/admin/hero-slides", json={"media_id": img["id"], "alt_text": "Slide"}, headers=h)
    assert slide.status_code == 201, slide.text
    r = client.post(f"/v1/admin/media/{img['id']}/archive", headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "media_in_use"
    assert r.json()["error"]["details"]["uses"][0]["kind"] == "hero_slide"
    r = client.post(f"/v1/admin/media/{img['id']}/archive", params={"force": "true"}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "archived"
    assert client.get(f"/v1/media/{img['id']}").status_code == 404
    assert img["id"] not in client.get("/v1/hero-slides").text


def test_members_only_pdf_not_on_media_route(client, signed_in, make_media):
    _, _, h = signed_in("content_editor")
    pdf = make_media(make_pdf(), "j.pdf")
    r = client.post("/v1/admin/publications", json={"slug": "test-journal-mo", "kind": "journal", "title": "Journal",
                                                    "pdf_media_id": pdf["id"], "access": "members_only"}, headers=h)
    assert r.status_code == 201, r.text
    assert client.get(f"/v1/media/{pdf['id']}").status_code == 404
    pub = make_media(make_pdf(), "p.pdf")
    r = client.get(f"/v1/media/{pub['id']}")
    assert r.status_code == 200 and r.headers["content-disposition"] == "attachment"


def test_raw_upload(client, db, signed_in, _temporary_storage):
    """POST /v1/admin/media/raw: the body is the file; same checks, limits and audit as the form upload."""
    _, _, h = signed_in("content_editor")
    r = client.post("/v1/admin/media/raw", params={"alt_text": "Alt", "filename": "me.jpg"},
                    content=make_image("JPEG", gps=True), headers={**h, "Content-Type": "image/jpeg"})
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["kind"] == "image" and j["alt_text"] == "Alt" and j["url"] == f"/v1/media/{j['id']}"
    row = db.execute(text("SELECT storage_key, original_filename FROM dcab.media_assets WHERE id = :i"),
                     {"i": j["id"]}).one()
    assert row.original_filename == "me.jpg" and "me.jpg" not in row.storage_key
    with Image.open(_temporary_storage / row.storage_key) as im:
        assert len(im.getexif()) == 0
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE action = 'content.media_uploaded' "
                           "AND entity_id = :i"), {"i": j["id"]}).scalar_one() == 1
    raw = lambda data, hh: client.post("/v1/admin/media/raw", content=data,
                                       headers={**hh, "Content-Type": "application/octet-stream"})
    assert raw(b"just text, not a picture" * 10, h).status_code == 415
    assert raw(b"", h).status_code == 415
    big_pdf = make_pdf() + b"0" * (25 * 1024 * 1024 + 10)
    r = raw(big_pdf, h)
    assert r.status_code == 413 and r.json()["error"]["code"] == "file_too_large"
    _, _, member = signed_in("member")
    assert raw(make_image(), member).status_code == 403
    assert raw(make_image(), {}).status_code == 401
