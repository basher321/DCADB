"""BE-09 member notifications and preferences (specs/backend/09_notifications_messages.md contract 3),
on staging, rolled back."""
from sqlalchemy import text


def _notify(db, uid, title, read=False):
    return str(db.execute(text("""INSERT INTO dcab.notifications (user_id, kind, title, body, read_at)
                                  VALUES (:u, 'general', :t, 'Body', CASE WHEN :r THEN now() END) RETURNING id"""),
                          {"u": uid, "t": title, "r": read}).scalar_one())


def test_list_unread_count_read_and_read_all(client, db, signed_in):
    uid, _, h = signed_in("member")
    ids = [_notify(db, uid, f"N{i}") for i in range(3)]
    _notify(db, uid, "old", read=True)
    assert client.get("/v1/me/notifications/unread-count", headers=h).json() == {"unread": 3}
    page = client.get("/v1/me/notifications?limit=2", headers=h).json()
    assert len(page["items"]) == 2 and page["next_cursor"]
    rest = client.get(f"/v1/me/notifications?limit=2&cursor={page['next_cursor']}", headers=h).json()
    assert len(rest["items"]) == 2 and rest["next_cursor"] is None
    assert len({i["id"] for i in page["items"] + rest["items"]}) == 4
    unread = client.get("/v1/me/notifications?unread_only=true", headers=h).json()["items"]
    assert {i["id"] for i in unread} == set(ids)
    assert client.post(f"/v1/me/notifications/{ids[0]}/read", headers=h).status_code == 200
    assert client.get("/v1/me/notifications/unread-count", headers=h).json() == {"unread": 2}
    assert client.post("/v1/me/notifications/read-all", headers=h).json() == {"marked": 2}
    assert client.get("/v1/me/notifications/unread-count", headers=h).json() == {"unread": 0}
    assert client.get("/v1/me/notifications/unread-count").status_code == 401


def test_other_users_notification_is_404(client, db, signed_in):
    other, _, _ = signed_in("member")
    nid = _notify(db, other, "Theirs")
    _, _, h = signed_in("member")
    r = client.post(f"/v1/me/notifications/{nid}/read", headers=h)
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    assert db.execute(text("SELECT read_at FROM dcab.notifications WHERE id = :i"), {"i": nid}).scalar_one() is None


def test_preferences_update_with_audit(client, db, signed_in):
    uid, _, h = signed_in("member")
    assert client.get("/v1/me/notification-preferences", headers=h).json() == {
        "email_optional_enabled": True, "sms_optional_enabled": True}
    body = {"email_optional_enabled": False, "sms_optional_enabled": True}
    assert client.put("/v1/me/notification-preferences", json=body, headers=h).json() == body
    assert client.get("/v1/me/notification-preferences", headers=h).json() == body
    audit = db.execute(text("""SELECT details FROM dcab.audit_logs WHERE action = 'member.preferences_changed'
                               AND actor_user_id = :u"""), {"u": uid}).scalars().all()
    assert len(audit) == 1 and audit[0]["after"] == body
    assert client.put("/v1/me/notification-preferences", json={**body, "extra": 1}, headers=h).status_code == 422
