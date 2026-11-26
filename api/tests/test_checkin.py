"""BE-07 check-in (rolled back)."""
from sqlalchemy import text


def test_check_in_results(client, db, make_event, make_member, signed_in):
    _, _, staff = signed_in("content_editor")
    e = make_event()
    other = make_event()
    m = make_member()
    t = client.post(f"/v1/events/{e['slug']}/register", json={}, headers=m["headers"]).json()["ticket_code"]
    url = f"/v1/admin/events/{e['id']}/check-in"
    r = client.post(url, json={"ticket_code": f"DCAB-TICKET:{t}", "method": "qr_scan"}, headers=staff)
    assert r.json() == {"result": "checked_in", "name": "Test Member", "ticket_code": t}
    r = client.post(url, json={"ticket_code": t}, headers=staff).json()
    assert r["result"] == "already_checked_in" and r["at"]
    assert db.execute(text("SELECT count(*) FROM dcab.event_attendance a JOIN dcab.event_registrations r "
                           "ON r.id = a.registration_id WHERE r.ticket_code = :t"), {"t": t}).scalar_one() == 1

    paid = make_event(fee_member=1000, fee_public=1000)
    pt = client.post(f"/v1/events/{paid['slug']}/register", json={}, headers=make_member()["headers"]).json()
    r = client.post(f"/v1/admin/events/{paid['id']}/check-in", json={"ticket_code": pt["ticket_code"]}, headers=staff)
    assert r.json()["result"] == "not_confirmed" and r.json()["status"] == "pending_payment"
    r = client.post(f"/v1/admin/events/{other['id']}/check-in", json={"ticket_code": t}, headers=staff).json()
    assert r["result"] == "wrong_event" and r["event_title"] == e["title"]
    assert client.post(url, json={"ticket_code": "AAAAAAAAAA"}, headers=staff).json()["result"] == "not_found"
    assert client.post(url, json={"ticket_code": "bad"}, headers=staff).json()["result"] == "not_found"
    assert client.post(url, json={"ticket_code": t}, headers=m["headers"]).status_code == 403
