"""BE-25 chat without login (specs/backend/25_guest_chat.md), on staging, rolled back."""
import re

from sqlalchemy import text



def start(client, name="Visitor Rahman", phone="01712-345678"):
    client.cookies.clear()
    r = client.post("/v1/chat/guest", json={"full_name": name, "phone": phone})
    client.cookies.clear()  # the tests send the cookie themselves
    return r


def guest(client, db, name="Visitor Rahman", phone="01712-345678"):
    r = start(client, name, phone)
    assert r.status_code == 200, r.text
    token = re.search(r"dcab_session=([^;]+)", r.headers["set-cookie"]).group(1)
    from app.core.security import token_hash
    uid = db.execute(text("SELECT user_id FROM dcab.user_sessions WHERE token_hash = :h"),
                     {"h": token_hash(token)}).scalar_one()
    return str(uid), {"Cookie": f"dcab_session={token}"}


def test_start_as_guest_gives_a_chat_session(client, db):
    r = start(client)
    assert r.status_code == 200 and r.json() == {"guest": True, "name": "Visitor Rahman"}
    assert "dcab_session=" in r.headers["set-cookie"] and "HttpOnly" in r.headers["set-cookie"]
    uid, h = guest(client, db, "Second Visitor")
    row = db.execute(text("""SELECT u.email, u.role, u.status, g.phone FROM dcab.users u
                             JOIN dcab.chat_guests g ON g.user_id = u.id WHERE u.id = :u"""), {"u": uid}).mappings().one()
    assert row["email"].endswith("@guest.invalid") and row["role"] == "member" and row["status"] == "active"
    assert row["phone"] == "+8801712345678"
    assert client.get("/v1/chat/me", headers=h).json() == {"guest": True, "name": "Second Visitor"}
    assert client.get("/v1/chat/chats", headers=h).status_code == 200
    audit = db.execute(text("SELECT details FROM dcab.audit_logs WHERE action = 'chat.guest_started' AND actor_user_id = :u"),
                       {"u": uid}).scalar_one()
    assert "8801712345678" not in str(audit)


def test_one_phone_twice_is_two_guests_and_never_opens_the_first(client, db):
    a, _ = guest(client, db, "First Person", "01812345678")
    b, _ = guest(client, db, "Someone Else", "01812345678")
    assert a != b


def test_bad_input_signed_in_and_ip_limit(client, db, signed_in):
    assert start(client, phone="12345").status_code == 422
    assert start(client, name=" ").status_code == 422
    _, _, h = signed_in("member")
    r = client.post("/v1/chat/guest", json={"full_name": "Me Again", "phone": "01712345678"}, headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_signed_in"
    codes = [start(client, f"Guest {i}").status_code for i in range(6)]
    assert codes == [200] * 5 + [429]  # 5 starts per hour per network


def test_guest_finds_staff_and_directory_members_only(client, db, signed_in, make_member):
    listed = make_member(name="Zebra Listed", visible=True)
    hidden = make_member(name="Zebra Hidden", visible=False)
    staff, _, _ = signed_in("finance")
    db.execute(text("UPDATE dcab.users SET full_name = 'Zebra Staff' WHERE id = :u"), {"u": staff})
    other_guest, _ = guest(client, db, "Zebra Guest")
    _, h = guest(client, db, "Asking Visitor")
    names = {p["name"] for p in client.get("/v1/chat/people", params={"q": "Zebra"}, headers=h).json()["items"]}
    assert names == {"Zebra Listed", "Zebra Staff"}
    assert client.post("/v1/chat/chats/direct", json={"user_id": hidden["user_id"]}, headers=h).status_code == 422
    assert client.post("/v1/chat/chats/direct", json={"user_id": other_guest}, headers=h).status_code == 422
    # members never find guests
    assert "Zebra Guest" not in {p["name"] for p in client.get("/v1/chat/people", params={"q": "Zebra"},
                                                               headers=listed["headers"]).json()["items"]}


def test_guest_chats_with_a_member_who_sees_guest_and_phone(client, db, make_member):
    m = make_member(name="Listed Member", visible=True)
    gid, h = guest(client, db, "Curious Visitor", "01912345678")
    chat = client.post("/v1/chat/chats/direct", json={"user_id": m["user_id"]}, headers=h)
    assert chat.status_code == 200, chat.text
    cid = chat.json()["id"]
    assert client.post(f"/v1/chat/chats/{cid}/messages", json={"body": "Hello member"}, headers=h).status_code == 201
    detail = client.get(f"/v1/chat/chats/{cid}", headers=m["headers"]).json()
    me_guest = next(p["person"] for p in detail["participants"] if p["person"]["id"] == gid)
    assert me_guest["badge"] == "Guest" and me_guest["subtitle"] == "+8801912345678"
    # the guest never sees the member's own phone or email
    member_seen = next(p["person"] for p in client.get(f"/v1/chat/chats/{cid}", headers=h).json()["participants"]
                       if p["person"]["id"] == m["user_id"])
    assert member_seen["badge"] == "Member" and "@" not in str(member_seen)
    r = client.post(f"/v1/chat/chats/{cid}/messages", json={"body": "Hello guest"}, headers=m["headers"])
    assert r.status_code == 201
    # one test = one transaction = one now(): compare without order
    assert sorted(x["body"] for x in client.get(f"/v1/chat/chats/{cid}/messages", headers=h).json()["items"]) == \
        ["Hello guest", "Hello member"]
    # the member can block the guest
    assert client.put(f"/v1/chat/blocks/{gid}", json={"blocked": True}, headers=m["headers"]).status_code == 200
    assert client.post(f"/v1/chat/chats/{cid}/messages", json={"body": "Again"}, headers=h).status_code == 403


def test_guest_cannot_group_upload_or_forward(client, db, make_member):
    m = make_member(name="Group Target", visible=True)
    _, h = guest(client, db)
    r = client.post("/v1/chat/chats/group", json={"title": "Mine", "user_ids": [m["user_id"]]}, headers=h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "guest_not_allowed"
    r = client.post("/v1/chat/attachments", files={"file": ("a.txt", b"hello", "text/plain")}, headers=h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "guest_not_allowed"
    cid = client.post("/v1/chat/chats/direct", json={"user_id": m["user_id"]}, headers=h).json()["id"]
    msg = client.post(f"/v1/chat/chats/{cid}/messages", json={"body": "Hi"}, headers=h).json()
    r = client.post(f"/v1/chat/chats/{cid}/messages/{msg['id']}/forward", json={"chat_ids": [cid]}, headers=h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "guest_not_allowed"


def test_guest_cannot_be_added_to_a_group(client, db, make_member):
    a = make_member(name="Admin Member", visible=True)
    b = make_member(name="Other Member", visible=True)
    gid, _ = guest(client, db)
    r = client.post("/v1/chat/chats/group", json={"title": "Members", "user_ids": [b["user_id"], gid]},
                    headers=a["headers"])
    assert r.status_code == 422


def test_guest_new_chat_limit(client, db, make_member):
    targets = [make_member(name=f"Limit Target {i}", visible=True) for i in range(11)]
    _, h = guest(client, db)
    codes = [client.post("/v1/chat/chats/direct", json={"user_id": t["user_id"]}, headers=h).status_code
             for t in targets]
    assert codes[:10] == [200] * 10 and codes[10] == 429


def test_guests_get_no_whatsapp_numbers(client, db):
    from app.settings_admin import _store
    _store(db, "whatsapp.numbers", "Help: 8801712345678", False, None)
    _, h = guest(client, db)
    assert client.get("/v1/assistant/whatsapp", headers=h).json() == {"numbers": [], "text": ""}
