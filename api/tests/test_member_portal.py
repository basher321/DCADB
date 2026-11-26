"""BE-05 member portal: overview, profile, photo, digital ID (rolled back; files in tmp_path)."""
from datetime import timedelta

from sqlalchemy import text

from app.core.numbers import dhaka_today
from conftest import make_image, make_pdf


def test_non_member_gets_not_a_member(client, signed_in):
    _, _, h = signed_in("member")
    for path in ("/v1/me/member", "/v1/me/membership", "/v1/me/digital-id", "/v1/me/digital-id/qr.png"):
        r = client.get(path, headers=h)
        assert r.status_code == 404 and r.json()["error"]["code"] == "not_a_member", path
    assert client.get("/v1/me/member").status_code == 401


def test_overview_days_left(client, make_member):
    m = make_member(valid_until=dhaka_today() + timedelta(days=40))
    o = client.get("/v1/me/member", headers=m["headers"]).json()
    assert o["member_no"] == m["member_no"] and o["days_left"] == 40 and o["status"] == "active"
    life = make_member("life")
    assert client.get("/v1/me/member", headers=life["headers"]).json()["days_left"] is None
    old = make_member(valid_until=dhaka_today() - timedelta(days=3), status="expired")
    assert client.get("/v1/me/member", headers=old["headers"]).json()["days_left"] == 0


def test_profile_edit(client, db, make_member):
    m = make_member()
    r = client.patch("/v1/me/member", json={"full_name": "New Name"}, headers=m["headers"])
    assert r.status_code == 422
    r = client.patch("/v1/me/member", json={"city": "Sylhet", "division": "sylhet", "show_in_directory": False,
                                            "bio": "Hello"}, headers=m["headers"])
    assert r.status_code == 200 and r.json()["city"] == "Sylhet" and r.json()["show_in_directory"] is False
    a = db.execute(text("SELECT details FROM dcab.audit_logs WHERE entity_id = :m AND action = 'member.profile_updated'"),
                   {"m": m["member_id"]}).scalar_one()
    assert a["changed"]["city"] == ["Dhaka", "Sylhet"]


def test_photo_upload(client, db, make_member):
    m = make_member(profession="Photo uploader")
    url = "/v1/me/member/photo"
    big = make_image("PNG", size=(1, 1)) + b"\x00" * (3 * 1024 * 1024)
    r = client.post(url, files={"file": ("big.png", big, "image/png")}, headers=m["headers"])
    assert r.status_code == 413
    r = client.post(url, files={"file": ("cv.pdf", make_pdf(), "application/pdf")}, headers=m["headers"])
    assert r.status_code == 415
    first = client.post(url, files={"file": ("me.jpg", make_image(), "image/jpeg")}, headers=m["headers"])
    assert first.status_code == 200 and first.json()["photo_url"]
    listed = client.get("/v1/directory", params={"q": "Photo uploader"}).json()["items"][0]["photo_url"]
    second = client.post(url, files={"file": ("me2.jpg", make_image(size=(80, 60)), "image/jpeg")},
                         headers=m["headers"]).json()
    assert second["photo_url"] != first.json()["photo_url"]
    assert client.get("/v1/directory", params={"q": "Photo uploader"}).json()["items"][0]["photo_url"] != listed
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :m AND action = "
                           "'member.photo_changed'"), {"m": m["member_id"]}).scalar_one() == 2


def test_digital_id(client, make_member):
    m = make_member()
    d = client.get("/v1/me/digital-id", headers=m["headers"]).json()
    assert d["verify_url"] == f"https://dcaban.org/verify/{m['verify_code']}" and d["member_no"] == m["member_no"]
    svg = d["qr_svg"]
    assert svg.startswith("<svg") and "<script" not in svg.lower() and "href" not in svg.lower()
    assert "http" not in svg.lower()
    png = client.get("/v1/me/digital-id/qr.png", headers=m["headers"])
    assert png.status_code == 200 and png.content.startswith(b"\x89PNG") and png.headers["cache-control"] == "no-store"
