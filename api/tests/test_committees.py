"""BE-08 committees and leadership (rolled back; photos in tmp_path)."""
import io

from PIL import Image
from sqlalchemy import text

from conftest import make_image

ORDER = ["founder_president", "sr_vice_president", "vice_president", "director", "adviser", "general_secretary",
         "joint_secretary", "treasurer", "executive_member"]


def _fresh_central(client, db, h):
    db.execute(text("UPDATE dcab.committees SET is_active = false WHERE is_active"))  # sample data, rolled back
    r = client.post("/v1/admin/committees", json={"name": "Test Central Committee", "kind": "central"}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_central_unique_and_leadership_order(client, db, signed_in, make_member):
    _, _, h = signed_in("content_editor")
    c = _fresh_central(client, db, h)
    again = client.post("/v1/admin/committees", json={"name": "Another Central", "kind": "central"}, headers=h)
    assert again.status_code == 409 and again.json()["error"]["code"] == "committee_exists"
    for pos in reversed(ORDER):
        r = client.post(f"/v1/admin/committees/{c['id']}/members", json={"full_name": f"Person {pos}", "position": pos},
                        headers=h)
        assert r.status_code == 201, r.text
    d1 = client.post(f"/v1/admin/committees/{c['id']}/members",
                     json={"full_name": "Zed Director", "position": "director", "serial_no": 1}, headers=h).json()
    d2 = client.post(f"/v1/admin/committees/{c['id']}/members",
                     json={"full_name": "Amy Director", "position": "director", "serial_no": 1}, headers=h).json()
    lead = client.get("/v1/leadership")
    assert lead.headers["cache-control"] == "public, max-age=60"
    positions = [p["position"] for p in lead.json()]
    assert positions == sorted(positions, key=ORDER.index)
    directors = [p["full_name"] for p in lead.json() if p["position"] == "director"]
    assert directors.index("Amy Director") < directors.index("Zed Director")  # same serial: by name
    d0 = next(p for p in lead.json() if p["full_name"] == "Person director")
    r = client.patch(f"/v1/admin/committees/{c['id']}/order", json={"position": "director",
                                                                    "ids": [d1["id"], d0["id"], d2["id"]]}, headers=h)
    assert r.status_code == 200
    directors = [p["full_name"] for p in client.get("/v1/leadership").json() if p["position"] == "director"]
    assert directors == ["Zed Director", "Person director", "Amy Director"]
    assert client.patch(f"/v1/admin/committees/{c['id']}/order", json={"position": "director", "ids": [d1["id"]]},
                        headers=h).status_code == 422
    assert all(p["initials"] for p in client.get("/v1/leadership").json())

    m = make_member(name="Linked Member")
    r = client.post(f"/v1/admin/committees/{c['id']}/members", json={"position": "executive_member",
                                                                    "member_no": m["member_no"]}, headers=h)
    assert r.status_code == 201 and r.json()["full_name"] == "Linked Member" and r.json()["member_no"] == m["member_no"]
    r = client.post(f"/v1/admin/committees/{c['id']}/members", json={"position": "director",
                                                                    "member_no": m["member_no"]}, headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_on_committee"
    assert "member_id" not in client.get("/v1/leadership").text
    assert db.execute(text("SELECT count(*) FROM dcab.audit_logs WHERE entity_id = :c AND action = 'committee.created'"),
                      {"c": c["id"]}).scalar_one() == 1


def test_photo_end_and_dissolve(client, db, signed_in, _temporary_storage):
    _, _, h = signed_in("content_editor")
    c = _fresh_central(client, db, h)
    p = client.post(f"/v1/admin/committees/{c['id']}/members", json={"full_name": "Photo Person",
                                                                    "position": "treasurer"}, headers=h).json()
    r = client.post(f"/v1/admin/committee-members/{p['id']}/photo",
                    files={"file": ("p.png", make_image("PNG", size=(1200, 600)), "image/png")}, headers=h)
    assert r.status_code == 200, r.text
    url1 = r.json()["photo_url"]
    photo = client.get(url1)
    assert photo.status_code == 200 and photo.headers["cache-control"] == "public, max-age=31536000, immutable"
    with Image.open(io.BytesIO(photo.content)) as im:
        assert im.size == (800, 800)
    url2 = client.post(f"/v1/admin/committee-members/{p['id']}/photo",
                       files={"file": ("q.jpg", make_image(size=(300, 900)), "image/jpeg")}, headers=h).json()["photo_url"]
    assert url1 != url2 and url1.split("?")[0] == url2.split("?")[0]
    assert next(x for x in client.get("/v1/leadership").json() if x["full_name"] == "Photo Person")["photo_url"] == url2

    r = client.post(f"/v1/admin/committee-members/{p['id']}/end", json={"ended_on": "2026-11-01"}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "former"
    assert "Photo Person" not in client.get("/v1/leadership").text
    assert client.get(url2).status_code == 404

    client.post(f"/v1/admin/committees/{c['id']}/members", json={"full_name": "Last Person", "position": "treasurer"},
                headers=h)
    r = client.post(f"/v1/admin/committees/{c['id']}/dissolve", json={"dissolved_on": "2026-11-26"}, headers=h)
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert client.get("/v1/leadership").json() == []


def test_leadership_placeholder_positions(client, db, signed_in):
    """BE-13: content staff choose the positions whose empty card the Leadership page shows."""
    _, _, h = signed_in("content_editor")
    url = "/v1/admin/leadership/placeholder-positions"
    r = client.put(url, json={"positions": ["vice_president", "general_secretary"]}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json() == {"positions": ["vice_president", "general_secretary"]}
    assert client.get(url, headers=h).json() == {"positions": ["vice_president", "general_secretary"]}
    assert client.get("/v1/settings/public").json()["leadership.placeholder_positions"] == \
        ["vice_president", "general_secretary"]
    assert db.execute(text("""SELECT count(*) FROM dcab.audit_logs WHERE action = 'settings.changed'
                              AND details->>'key' = 'leadership.placeholder_positions'""")).scalar_one() >= 1
    r = client.put(url, json={"positions": ["director", "director"]}, headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    assert client.put(url, json={"positions": ["king"]}, headers=h).status_code == 422
    assert client.put(url, json={"positions": [], "extra": 1}, headers=h).status_code == 422
    assert client.put(url, json={"positions": []}, headers=h).json() == {"positions": []}
    _, _, mh = signed_in("member")
    assert client.put(url, json={"positions": []}, headers=mh).status_code == 403
    assert client.get(url).status_code == 401
