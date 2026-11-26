"""BE-07 public events, courses and certificate check (rolled back)."""
from sqlalchemy import text


def test_lists_order_drafts_and_no_online_url(client, make_event):
    soon = make_event(starts_in_hours=2, mode="online", title="Soonest test event ZZQ")
    later = make_event(starts_in_hours=500, mode="hybrid", title="Later test event ZZQ")
    draft = make_event(status="draft", title="Draft test event ZZQ")
    past = make_event(starts_in_hours=-48, hours=2, title="Past test event ZZQ")
    up = client.get("/v1/events", params={"when": "upcoming", "limit": 50}).json()
    slugs = [i["slug"] for i in up["items"]]
    starts = [i["starts_at"] for i in up["items"]]
    assert starts == sorted(starts) and draft["slug"] not in slugs and past["slug"] not in slugs
    assert soon["slug"] in slugs or up["total"] > 50
    pst = client.get("/v1/events", params={"when": "past", "limit": 50}).json()
    assert [i["starts_at"] for i in pst["items"]] == sorted([i["starts_at"] for i in pst["items"]], reverse=True)
    for path in ("/v1/events?limit=50", f"/v1/events/{soon['slug']}", f"/v1/events/{later['slug']}",
                 "/v1/events/featured"):
        r = client.get(path)
        assert "online_url" not in r.text and "secret-room" not in r.text, path
    assert client.get(f"/v1/events/{draft['slug']}").status_code == 404
    assert client.get("/v1/events", params={"limit": 51}).status_code == 422


def test_featured_and_seats(client, db, make_event, signed_in):
    for _ in range(4):
        make_event(featured=True, starts_in_hours=1)
    feat = client.get("/v1/events/featured").json()
    assert len(feat) == 3 and all(e["is_featured"] for e in feat)
    e = make_event(capacity=3)
    uid, _, h = signed_in("member")
    client.post(f"/v1/events/{e['slug']}/register", json={}, headers=h)
    assert client.get(f"/v1/events/{e['slug']}").json()["seats_left"] == 2


def test_courses_public(client, make_course):
    c = make_course(cpd=8)
    make_course(status="draft")
    r = client.get(f"/v1/training/{c['slug']}")
    assert r.status_code == 200 and r.json()["cpd_points"] == 8
    slugs = [i["slug"] for i in client.get("/v1/training", params={"limit": 50}).json()["items"]]
    assert all("draft" not in s for s in slugs)


def test_certificate_verify(client, db, make_event, signed_in):
    from app.services import certificate_service
    uid, _, h = signed_in("member")
    e = make_event()
    reg = client.post(f"/v1/events/{e['slug']}/register", json={}, headers=h).json()
    cert, _ = certificate_service.issue_one(db, kind="event_attendance", user_id=uid, member_id=None,
                                            source_id=reg["registration_id"], title="Certificate of attendance: Test",
                                            recipient_name="Test Person")
    r = client.get(f"/v1/certificates/verify/{cert['verify_code']}")
    assert r.status_code == 200 and r.json()["is_valid"] is True and "user_id" not in r.text
    db.execute(text("UPDATE dcab.certificates SET status = 'revoked', revoked_at = now(), revoke_reason = 'test' "
                    "WHERE id = :c"), {"c": cert["id"]})
    assert client.get(f"/v1/certificates/verify/{cert['verify_code']}").json()["is_valid"] is False
    for bad in ("abc", "A" * 16, cert["verify_code"].lower()):
        r = client.get(f"/v1/certificates/verify/{bad}")
        assert r.status_code == 404 and r.json()["error"]["message"] == "This certificate could not be verified."
