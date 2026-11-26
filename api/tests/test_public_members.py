"""BE-05 public routes: stats, directory, member photos, QR verification (rolled back)."""
import io
from datetime import timedelta

from sqlalchemy import text

from app.core import storage
from app.core.numbers import dhaka_today
from conftest import make_image


def test_stats_counts_and_percentages(client, db, make_member):
    before = client.get("/v1/membership/stats").json()
    from app.api.public_members import reset_stats_cache
    make_member("life")
    make_member("life")
    make_member("professional")
    make_member("general", status="suspended")
    reset_stats_cache()
    after = client.get("/v1/membership/stats").json()
    b = {c["code"]: c["count"] for c in before["by_category"]}
    a = {c["code"]: c for c in after["by_category"]}
    assert after["total"] == before["total"] + 3
    assert a["life"]["count"] == b["life"] + 2 and a["professional"]["count"] == b["professional"] + 1
    assert a["general"]["count"] == b["general"]
    assert a["life"]["percent"] == round(a["life"]["count"] * 100 / after["total"], 1)
    make_member("life")
    assert client.get("/v1/membership/stats").json() == after  # cached for 5 minutes


def test_directory_search_hides_and_never_leaks(client, make_member):
    shown = make_member(profession="Quantumcooling specialist")
    make_member(profession="Quantumcooling specialist", status="suspended")
    make_member(profession="Quantumcooling specialist", visible=False)
    r = client.get("/v1/directory", params={"q": "QUANTUMCOOL"})
    assert r.status_code == 200
    assert [i["id"] for i in r.json()["items"]] == [shown["member_id"]] and r.json()["total"] == 1
    assert shown["email"] not in r.text and shown["verify_code"] not in r.text and "user_id" not in r.text
    assert set(r.json()["items"][0]) == {"id", "full_name", "profession", "organization", "designation", "city",
                                         "division", "category_name", "photo_url"}
    assert client.get("/v1/directory", params={"q": "%"}).json()["total"] == 0
    assert client.get("/v1/directory", params={"q": "x" * 61}).status_code == 422
    assert client.get("/v1/directory", params={"limit": 51}).status_code == 422
    assert client.get("/v1/directory", params={"q": "Quantumcooling", "division": "sylhet"}).json()["total"] == 0


def test_member_photo_public_only_when_listed(client, db, make_member, _temporary_storage):
    m = make_member(profession="Photo person")
    hidden = make_member(visible=False)
    for who in (m, hidden):
        f = storage.save_upload(io.BytesIO(make_image()), f"public/member-photos/{who['member_id']}", images_only=True)
        db.execute(text("UPDATE dcab.members SET photo_storage_key = :k WHERE id = :m"),
                   {"k": f.key, "m": who["member_id"]})
    item = client.get("/v1/directory", params={"q": "Photo person"}).json()["items"][0]
    assert item["photo_url"] and f"/v1/files/member-photos/{m['member_id']}" in item["photo_url"]
    r = client.get(f"/v1/files/member-photos/{m['member_id']}")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert r.headers["cache-control"] == "public, max-age=86400" and r.headers["etag"]
    assert client.get(f"/v1/files/member-photos/{m['member_id']}",
                      headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    assert client.get(f"/v1/files/member-photos/{hidden['member_id']}").status_code == 404


def test_verify(client, db, make_member):
    ok = make_member()
    r = client.get(f"/v1/verify/{ok['verify_code']}")
    assert r.status_code == 200 and r.json()["is_valid"] is True and r.json()["member_no"] == ok["member_no"]
    assert ok["email"] not in r.text and "user_id" not in r.text
    expired = make_member(valid_until=dhaka_today() - timedelta(days=1), status="expired")
    assert client.get(f"/v1/verify/{expired['verify_code']}").json()["is_valid"] is False
    suspended = make_member(status="suspended")
    assert client.get(f"/v1/verify/{suspended['verify_code']}").json()["is_valid"] is False
    for bad in ("abc", ok["verify_code"].lower(), "A" * 22 + "-", "Z" * 22):
        r = client.get(f"/v1/verify/{bad}")
        assert r.status_code == 404 and r.json()["error"]["message"] == "This ID could not be verified."

