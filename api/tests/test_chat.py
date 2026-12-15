"""BE-17 chats between people (specs/backend/17_chat.md), on staging, rolled back."""
import io
import zipfile

import pytest
from sqlalchemy import text

from conftest import make_image, make_pdf

THUMB = "\U0001F44D"


@pytest.fixture()
def signed_in(db, signed_in):
    """BE-21: the chat is for staff and active members, so a "member" here is an active member
    (member=False: an account that only registered or applied)."""
    def make(role="member", status="active", member=True):
        uid, email, headers = signed_in(role, status)
        if role == "member" and member:
            no = db.execute(text("SELECT dcab.next_member_no(2098)")).scalar_one()
            db.execute(text("""INSERT INTO dcab.members (member_no, user_id, category_id, status, display_name, city,
                                                         division, joined_on, valid_until, directory_visible)
                               SELECT :no, :u, id, 'active', 'Test member', 'Dhaka', 'dhaka', DATE '2025-01-01',
                                      DATE '2099-12-31', false
                               FROM dcab.membership_categories WHERE code = 'general'"""), {"no": no, "u": uid})
        return uid, email, headers
    return make


def _direct(client, h, other):
    r = client.post("/v1/chat/chats/direct", json={"user_id": other}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _send(client, h, chat_id, body="Hello", **extra):
    r = client.post(f"/v1/chat/chats/{chat_id}/messages", json={"body": body, **extra}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _msgs(client, h, chat_id, **params):
    r = client.get(f"/v1/chat/chats/{chat_id}/messages", params=params, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _age(db, message_id, minutes):
    """Make a message older (one test = one transaction = one now()); its chat's people joined before it."""
    db.execute(text("""UPDATE dcab.chat_messages SET created_at = created_at - make_interval(mins => :m)
                       WHERE id = :i"""), {"m": minutes, "i": message_id})
    db.execute(text("""UPDATE dcab.chat_participants SET joined_at = now() - interval '100 hours'
                       WHERE chat_id = (SELECT chat_id FROM dcab.chat_messages WHERE id = :i)"""), {"i": message_id})


def test_people_search_never_shows_email_or_phone(client, db, signed_in):
    _, _, h = signed_in("member")
    uid, email, _ = signed_in("finance")
    db.execute(text("UPDATE dcab.users SET full_name = 'Zebra Findable Person' WHERE id = :u"), {"u": uid})
    r = client.get("/v1/chat/people", params={"q": "Findable"}, headers=h)
    assert r.status_code == 200
    items = r.json()["items"]
    assert [i["id"] for i in items] == [uid]
    assert items[0]["badge"] == "DCAB staff" and items[0]["name"] == "Zebra Findable Person"
    assert email not in r.text and "phone" not in items[0] and "email" not in items[0]
    assert client.get("/v1/chat/people", params={"q": "Findable"}).status_code == 401
    assert client.get("/v1/chat/people", params={"q": "x"}, headers=h).status_code == 422


def test_direct_chat_is_created_once_and_not_with_self(client, signed_in):
    a, _, ha = signed_in("member")
    b, _, hb = signed_in("member")
    c1 = _direct(client, ha, b)
    c2 = _direct(client, hb, a)
    assert c1["id"] == c2["id"] and c1["kind"] == "direct" and c1["other_user_id"] == b
    assert client.post("/v1/chat/chats/direct", json={"user_id": a}, headers=ha).status_code == 422


def test_send_ticks_unread_and_read(client, signed_in):
    a, _, ha = signed_in("member")
    b, _, hb = signed_in("member")
    chat = _direct(client, ha, b)["id"]
    m = _send(client, ha, chat, "Hi there")
    assert m["status"] == "sent" and m["mine"] and m["body"] == "Hi there"
    # b's app fetches the unread count -> delivered
    assert client.get("/v1/chat/unread", headers=hb).json() == {"unread_chats": 1, "unread_messages": 1}
    page = _msgs(client, ha, chat)
    assert page["items"][-1]["status"] == "delivered"
    lst = client.get("/v1/chat/chats", headers=hb).json()["items"]
    assert lst[0]["id"] == chat and lst[0]["unread"] == 1 and lst[0]["last_message"]["preview"] == "Hi there"
    assert client.post(f"/v1/chat/chats/{chat}/read", headers=hb).status_code == 200
    assert _msgs(client, ha, chat)["items"][-1]["status"] == "read"
    assert client.get("/v1/chat/unread", headers=hb).json() == {"unread_chats": 0, "unread_messages": 0}
    assert client.get("/v1/chat/chats", headers=ha).json()["items"][0]["last_message"]["status"] == "read"


def test_outsider_gets_404_everywhere(client, signed_in):
    a, _, ha = signed_in("member")
    b, _, _ = signed_in("member")
    _, _, hx = signed_in("member")
    chat = _direct(client, ha, b)["id"]
    m = _send(client, ha, chat)
    for r in (client.get(f"/v1/chat/chats/{chat}", headers=hx),
              client.get(f"/v1/chat/chats/{chat}/messages", headers=hx),
              client.post(f"/v1/chat/chats/{chat}/messages", json={"body": "x"}, headers=hx),
              client.post(f"/v1/chat/chats/{chat}/read", headers=hx),
              client.put(f"/v1/chat/chats/{chat}/messages/{m['id']}/reaction", json={"emoji": THUMB}, headers=hx)):
        assert r.status_code == 404, r.text
    assert client.get("/v1/chat/chats", headers=hx).json()["items"] == []


def test_reply_edit_window_delete_and_reaction(client, db, signed_in):
    a, _, ha = signed_in("member")
    b, _, hb = signed_in("member")
    chat = _direct(client, ha, b)["id"]
    first = _send(client, ha, chat, "Question?")
    reply = _send(client, hb, chat, "Answer", reply_to_id=first["id"])
    assert reply["reply_to"]["id"] == first["id"] and reply["reply_to"]["preview"] == "Question?"
    # edit: only own text, within 15 minutes
    assert client.patch(f"/v1/chat/chats/{chat}/messages/{reply['id']}", json={"body": "x"}, headers=ha).status_code == 403
    r = client.patch(f"/v1/chat/chats/{chat}/messages/{first['id']}", json={"body": "Question, edited"}, headers=ha)
    assert r.status_code == 200 and r.json()["edited"] and r.json()["body"] == "Question, edited"
    _age(db, first["id"], 16)
    r = client.patch(f"/v1/chat/chats/{chat}/messages/{first['id']}", json={"body": "late"}, headers=ha)
    assert r.status_code == 409 and r.json()["error"]["code"] == "too_late"
    # reaction: one per person, change and remove
    url = f"/v1/chat/chats/{chat}/messages/{first['id']}/reaction"
    assert client.put(url, json={"emoji": THUMB}, headers=hb).json()["reactions"] == [{"emoji": THUMB, "count": 1, "mine": True}]
    heart = "❤️"
    assert client.put(url, json={"emoji": heart}, headers=hb).json()["reactions"] == [{"emoji": heart, "count": 1, "mine": True}]
    assert client.put(url, json={"emoji": None}, headers=hb).json()["reactions"] == []
    assert client.put(url, json={"emoji": "x"}, headers=hb).status_code == 422
    # delete for everyone: own only; text gone for both; the reply's quote says deleted
    assert client.post(f"/v1/chat/chats/{chat}/messages/{first['id']}/delete", headers=hb).status_code == 403
    d = client.post(f"/v1/chat/chats/{chat}/messages/{first['id']}/delete", headers=ha).json()
    assert d["deleted"] and d["body"] is None
    items = {i["id"]: i for i in _msgs(client, hb, chat)["items"]}
    assert items[first["id"]]["deleted"] and items[first["id"]]["body"] is None
    assert items[reply["id"]]["reply_to"]["preview"] == "This message was deleted"
    assert db.execute(text("SELECT body FROM dcab.chat_messages WHERE id = :i"), {"i": first["id"]}).scalar() is None
    old = _send(client, ha, chat, "old one")
    _age(db, old["id"], 49 * 60)
    assert client.post(f"/v1/chat/chats/{chat}/messages/{old['id']}/delete", headers=ha).status_code == 409


def test_since_poll_returns_changes_after_the_given_time(client, signed_in):
    a, _, ha = signed_in("member")
    b, _, hb = signed_in("member")
    chat = _direct(client, ha, b)["id"]
    m1 = _send(client, ha, chat, "one")
    page = _msgs(client, hb, chat)
    assert [i["id"] for i in page["items"]] == [m1["id"]]
    # next_since lies 10 s before the server time, so a write committed just before the poll is not missed
    m2 = _send(client, ha, chat, "two")
    assert {i["id"] for i in _msgs(client, hb, chat, since=page["next_since"])["items"]} == {m1["id"], m2["id"]}
    assert _msgs(client, hb, chat, since="2999-01-01T00:00:00+00:00")["items"] == []


def test_paging_older_messages(client, db, signed_in):
    a, _, ha = signed_in("member")
    b, _, _ = signed_in("member")
    chat = _direct(client, ha, b)["id"]
    ids = [_send(client, ha, chat, f"m{i}")["id"] for i in range(5)]
    for n, i in enumerate(ids):
        db.execute(text("UPDATE dcab.chat_messages SET created_at = now() - make_interval(secs => :s) WHERE id = :i"),
                   {"s": 50 - n, "i": i})
    db.execute(text("UPDATE dcab.chat_participants SET joined_at = now() - interval '1 hour' WHERE chat_id = :c"),
               {"c": chat})
    p1 = _msgs(client, ha, chat, limit=3)
    assert [i["body"] for i in p1["items"]] == ["m2", "m3", "m4"] and p1["next_cursor"]
    p2 = _msgs(client, ha, chat, limit=3, before=p1["next_cursor"])
    assert [i["body"] for i in p2["items"]] == ["m0", "m1"] and p2["next_cursor"] is None
    found = _msgs(client, ha, chat, q="m3")["items"]
    assert [i["body"] for i in found] == ["m3"]


def test_delete_chat_hides_old_messages_until_a_new_one(client, db, signed_in):
    a, _, ha = signed_in("member")
    b, _, hb = signed_in("member")
    chat = _direct(client, ha, b)["id"]
    old = _send(client, hb, chat, "before")
    db.execute(text("UPDATE dcab.chat_messages SET created_at = now() - interval '1 minute' WHERE id = :i"),
               {"i": old["id"]})
    db.execute(text("UPDATE dcab.chat_participants SET joined_at = now() - interval '1 hour' WHERE chat_id = :c"),
               {"c": chat})
    assert client.post(f"/v1/chat/chats/{chat}/delete", headers=ha).status_code == 200
    db.execute(text("""UPDATE dcab.chat_participants SET cleared_at = now() - interval '30 seconds'
                       WHERE chat_id = :c AND user_id = :u"""), {"c": chat, "u": a})
    assert client.get("/v1/chat/chats", headers=ha).json()["items"] == []
    _send(client, hb, chat, "after")
    lst = client.get("/v1/chat/chats", headers=ha).json()["items"]
    assert [c["id"] for c in lst] == [chat]
    assert [i["body"] for i in _msgs(client, ha, chat)["items"]] == ["after"]
    assert [i["body"] for i in _msgs(client, hb, chat)["items"]] == ["before", "after"]


def test_block_stops_direct_messages_both_ways(client, signed_in):
    a, _, ha = signed_in("member")
    b, _, hb = signed_in("member")
    chat = _direct(client, ha, b)["id"]
    assert client.put(f"/v1/chat/blocks/{b}", json={"blocked": True}, headers=ha).json() == {"blocked": True}
    for h in (ha, hb):
        r = client.post(f"/v1/chat/chats/{chat}/messages", json={"body": "x"}, headers=h)
        assert r.status_code == 403 and r.json()["error"]["code"] == "blocked"
    assert client.get("/v1/chat/chats/" + chat, headers=ha).json()["chat"]["blocked"] is True
    client.put(f"/v1/chat/blocks/{b}", json={"blocked": False}, headers=ha)
    _send(client, hb, chat, "back")


def test_group_admin_rules_and_leaving(client, db, signed_in):
    a, _, ha = signed_in("member")
    b, _, hb = signed_in("member")
    c, _, hc = signed_in("member")
    d, _, _ = signed_in("member")
    r = client.post("/v1/chat/chats/group", json={"title": "Engineers", "user_ids": [b, c]}, headers=ha)
    assert r.status_code == 201 and r.json()["title"] == "Engineers" and r.json()["role"] == "admin"
    g = r.json()["id"]
    assert "created the group" in _msgs(client, hb, g)["items"][0]["body"]
    # only admins manage the group
    assert client.post(f"/v1/chat/chats/{g}/participants", json={"user_ids": [d]}, headers=hb).status_code == 403
    assert client.patch(f"/v1/chat/chats/{g}", json={"title": "x"}, headers=hb).status_code == 403
    det = client.post(f"/v1/chat/chats/{g}/participants", json={"user_ids": [d]}, headers=ha).json()
    assert {p["person"]["id"] for p in det["participants"]} == {a, b, c, d}
    assert client.patch(f"/v1/chat/chats/{g}", json={"title": "DC Engineers"}, headers=ha).json()["title"] == "DC Engineers"
    client.post(f"/v1/chat/chats/{g}/participants/{c}/remove", headers=ha)
    # (one test transaction = one now(): move the join and removal times apart)
    db.execute(text("UPDATE dcab.chat_participants SET joined_at = now() - interval '1 hour' WHERE chat_id = :g"), {"g": g})
    db.execute(text("""UPDATE dcab.chat_participants SET left_at = now() - interval '1 second'
                       WHERE chat_id = :g AND user_id = :u"""), {"g": g, "u": c})
    r = client.post(f"/v1/chat/chats/{g}/messages", json={"body": "still here?"}, headers=hc)
    assert r.status_code == 403
    m = _send(client, hb, g, "group hello")
    assert m["status"] == "sent"
    # the removed person does not see messages sent after removal
    assert "group hello" not in [i["body"] for i in _msgs(client, hc, g)["items"]]
    # the last admin leaves -> the longest-standing person becomes admin
    assert client.post(f"/v1/chat/chats/{g}/leave", headers=ha).json()["active"] is False
    roles = {p["person"]["id"]: p["role"] for p in client.get(f"/v1/chat/chats/{g}", headers=hb).json()["participants"]}
    assert a not in roles and "admin" in roles.values()


def test_forward_pin_archive_mute_and_typing(client, signed_in):
    a, _, ha = signed_in("member")
    b, _, hb = signed_in("member")
    c, _, hc = signed_in("member")
    ab = _direct(client, ha, b)["id"]
    ac = _direct(client, ha, c)["id"]
    m = _send(client, hb, ab, "Pass this on")
    fw = client.post(f"/v1/chat/chats/{ab}/messages/{m['id']}/forward", json={"chat_ids": [ac]}, headers=ha)
    assert fw.status_code == 200 and fw.json()[0]["forwarded"] and fw.json()[0]["body"] == "Pass this on"
    assert _msgs(client, hc, ac)["items"][-1]["forwarded"]
    s = client.put(f"/v1/chat/chats/{ab}/settings", json={"pinned": True, "muted": True}, headers=ha).json()
    assert s["pinned"] and s["muted"]
    assert client.get("/v1/chat/chats", headers=ha).json()["items"][0]["id"] == ab
    client.put(f"/v1/chat/chats/{ab}/settings", json={"archived": True}, headers=ha)
    assert ab not in [x["id"] for x in client.get("/v1/chat/chats", headers=ha).json()["items"]]
    assert ab in [x["id"] for x in client.get("/v1/chat/chats?archived=true", headers=ha).json()["items"]]
    client.post(f"/v1/chat/chats/{ab}/typing", headers=hb)
    assert _msgs(client, ha, ab)["typing"] == ["Test member"]


def test_files_upload_send_and_access(client, db, signed_in):
    a, _, ha = signed_in("member")
    b, _, hb = signed_in("member")
    _, _, hx = signed_in("member")
    chat = _direct(client, ha, b)["id"]
    r = client.post("/v1/chat/attachments", files={"file": ("photo.jpg", make_image("JPEG", gps=True), "image/jpeg")},
                    headers=ha)
    assert r.status_code == 201, r.text
    att = r.json()
    assert att["kind"] == "image" and att["content_type"] == "image/jpeg"
    m = _send(client, ha, chat, "Look", attachment_id=att["id"])
    assert m["kind"] == "attachment" and m["attachment"]["id"] == att["id"]
    got = client.get(f"/v1/chat/files/{att['id']}", headers=hb)
    assert got.status_code == 200 and got.headers["content-type"] == "image/jpeg"
    assert got.headers["content-disposition"].startswith("inline") and got.headers["x-content-type-options"] == "nosniff"
    assert b"TestCamera" not in got.content  # metadata removed
    assert client.get(f"/v1/chat/files/{att['id']}?download=1", headers=hb).headers["content-disposition"].startswith("attachment")
    assert client.get(f"/v1/chat/files/{att['id']}", headers=hx).status_code == 404
    # someone else's upload cannot be sent
    assert client.post(f"/v1/chat/chats/{chat}/messages", json={"attachment_id": att["id"]}, headers=hb).status_code == 404
    # PDF is a download; a docx passes, a macro file and an exe do not
    pdf = client.post("/v1/chat/attachments", files={"file": ("a.pdf", make_pdf(), "application/pdf")}, headers=ha).json()
    assert pdf["kind"] == "document"
    _send(client, ha, chat, None, attachment_id=pdf["id"])
    assert client.get(f"/v1/chat/files/{pdf['id']}", headers=hb).headers["content-disposition"].startswith("attachment")

    def ooxml(main, macro=False):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("[Content_Types].xml", "<Types>" + ("macroEnabled" if macro else "") + "</Types>")
            z.writestr(main, "<x/>")
        return out.getvalue()
    r = client.post("/v1/chat/attachments", files={"file": ("r.docx", ooxml("word/document.xml"), "x")}, headers=ha)
    assert r.status_code == 201 and r.json()["content_type"].endswith("wordprocessingml.document")
    assert client.post("/v1/chat/attachments", files={"file": ("m.docm", ooxml("word/document.xml", True), "x")},
                       headers=ha).status_code == 415
    assert client.post("/v1/chat/attachments", files={"file": ("x.exe", b"MZ\x90\x00" + b"\x00" * 100, "x")},
                       headers=ha).status_code == 415
    txt = client.post("/v1/chat/attachments", files={"file": ("notes.csv", "a,b\n1,2\n".encode(), "text/csv")},
                      headers=ha).json()
    assert txt["content_type"] == "text/csv"
    voice = client.post("/v1/chat/attachments", data={"voice": "true"},
                        files={"file": ("v.webm", b"\x1a\x45\xdf\xa3" + b"\x00" * 200, "audio/webm")}, headers=ha)
    assert voice.status_code == 201 and voice.json()["kind"] == "voice" and voice.json()["content_type"] == "audio/webm"
    # deleted for everyone: the file is no longer reachable for the other person
    client.post(f"/v1/chat/chats/{chat}/messages/{m['id']}/delete", headers=ha)
    assert client.get(f"/v1/chat/files/{att['id']}", headers=hb).status_code == 404
    rows = db.execute(text("SELECT count(*) FROM dcab.chat_attachments WHERE uploaded_by = :u"), {"u": a}).scalar_one()
    assert rows == 5


# --- BE-21 full people; BE-25 everyone else chats as a guest (specs/backend/25_guest_chat.md) ----------------------

def test_members_and_staff_are_full_and_other_accounts_chat_as_guests(client, db, signed_in):
    member, _, hm = signed_in("member")  # an active member, not listed in the public directory
    staff, _, hs = signed_in("admin")
    plain, _, hp = signed_in("member", member=False)  # registered or applied, not a member
    db.execute(text("UPDATE dcab.users SET full_name = 'Quokka Chat Person' WHERE id = ANY(CAST(:ids AS uuid[]))"),
               {"ids": [member, staff, plain]})
    # full people never find guests
    r = client.get("/v1/chat/people", params={"q": "Quokka"}, headers=hm)
    assert r.status_code == 200 and {i["id"] for i in r.json()["items"]} == {staff}
    assert {i["id"] for i in client.get("/v1/chat/people", params={"q": "Quokka"}, headers=hs).json()["items"]} == {member}
    # the plain account is a guest now: it chats, finds staff (the member is not in the directory)
    for path in ("/v1/chat/people", "/v1/chat/chats", "/v1/chat/unread"):
        assert client.get(path, headers=hp).status_code == 200
    assert {i["id"] for i in client.get("/v1/chat/people", params={"q": "Quokka"}, headers=hp).json()["items"]} == {staff}
    assert client.get("/v1/chat/me", headers=hp).json() == {"guest": True, "name": "Quokka Chat Person"}
    assert client.get("/v1/chat/me", headers=hm).json()["guest"] is False
    # a member may open a chat with a guest (to reply), but guests are never in groups
    assert client.post("/v1/chat/chats/direct", json={"user_id": plain}, headers=hm).status_code == 200
    r = client.post("/v1/chat/chats/group", json={"title": "Mixed group", "user_ids": [staff, plain]}, headers=hm)
    assert r.status_code == 422
    # an expired member becomes a guest: still chats, but no groups
    db.execute(text("UPDATE dcab.members SET status = 'expired' WHERE user_id = :u"), {"u": member})
    assert client.get("/v1/chat/chats", headers=hm).status_code == 200
    r = client.post("/v1/chat/chats/group", json={"title": "No", "user_ids": [staff]}, headers=hm)
    assert r.status_code == 403 and r.json()["error"]["code"] == "guest_not_allowed"
