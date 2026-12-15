"""BE-17 chats between people in the database (specs/backend/17_chat.md).

Direct chats (one per pair) and groups; text, files, voice notes, replies, forwards, edits, deletes for
everyone, reactions, ticks (per participant delivered_at / last_read_at), typing, presence, pin, archive,
mute, delete chat (for me) and blocks. Email and phone are never returned. A person who is not in a
chat gets 404 for it. The app never deletes rows; removals are updates.
BE-25 (specs/backend/25_guest_chat.md): guests (no login, or an account without active membership) chat one
to one with staff and directory-listed members; a guest's typed phone is shown with the badge "Guest".
"""
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core import ratelimit, storage
from ..core.errors import AppError
from ..core.pagination import decode_cursor, encode_cursor, like_contains
from .media_service import safe_name
from .member_service import photo_url

STAFF_ROLES = ("content_editor", "finance", "admin", "super_admin")
EDIT_WINDOW = timedelta(minutes=15)
DELETE_WINDOW = timedelta(hours=48)
ONLINE_WINDOW = timedelta(seconds=60)
SINCE_OVERLAP = timedelta(seconds=10)
GROUP_MAX = 256
NEG = "'-infinity'::timestamptz"
# A message is visible to participant p: after p's delete-chat, not before p joined, not after p left.
VIS = (f"m.created_at > coalesce(p.cleared_at, {NEG}) AND m.created_at >= p.joined_at "
       "AND (p.left_at IS NULL OR m.created_at <= p.left_at)")
NAME = "coalesce(mm.display_name, uu.full_name)"
KIND_LABEL = {"image": "Photo", "video": "Video", "audio": "Audio", "voice": "Voice message"}


def _not_found():
    return AppError("not_found", "No such chat.", 404)


def _now(db: Session) -> datetime:
    return db.execute(text("SELECT now()")).scalar_one()


def _ids(values) -> list[str]:
    return [str(v) for v in values]


# --- people -------------------------------------------------------------------------------------------------------

PEOPLE_SQL = f"""
    SELECT uu.id, {NAME} AS name, uu.role, mm.status AS member_status, mm.id AS member_id,
           v.photo_storage_key, CASE WHEN v.id IS NOT NULL THEN mm.member_no END AS member_no,
           v.organization AS organization_name, pr.last_active_at,
           coalesce(b.is_active, false) AS blocked, g.phone AS guest_phone
    FROM dcab.users uu
    LEFT JOIN dcab.members mm ON mm.user_id = uu.id
    LEFT JOIN dcab.member_directory_v v ON v.id = mm.id
    LEFT JOIN dcab.chat_guests g ON g.user_id = uu.id
    LEFT JOIN dcab.chat_presence pr ON pr.user_id = uu.id
    LEFT JOIN dcab.chat_blocks b ON b.blocker_user_id = :me AND b.blocked_user_id = uu.id"""


# BE-21 full people: DCAB staff and active members. Everyone else who is active is a guest (BE-25,
# owner 2026-12-15): guests may chat one to one with staff and members listed in the public directory.
CHAT_OK = "(uu.role IN ('content_editor', 'finance', 'admin', 'super_admin') OR mm.status = 'active')"
GUEST_TARGET = "(uu.role IN ('content_editor', 'finance', 'admin', 'super_admin') OR (mm.status = 'active' AND v.id IS NOT NULL))"
ANY_ACTIVE = "true"
GUEST_NOT_ALLOWED = ("guest_not_allowed", "Guests can only chat one to one. Sign in as a DCAB member for this.", 403)


def may_chat(db: Session, user_id: str) -> bool:
    """BE-25: every active account may chat (full people fully, guests one to one)."""
    return db.execute(text("SELECT 1 FROM dcab.users WHERE id = :u AND status = 'active'"),
                      {"u": str(user_id)}).first() is not None


def is_full(db: Session, user_id: str) -> bool:
    """BE-21 staff or active member (WhatsApp numbers, groups, files)."""
    return db.execute(text(f"""SELECT 1 FROM dcab.users uu LEFT JOIN dcab.members mm ON mm.user_id = uu.id
                                WHERE uu.id = :u AND uu.status = 'active' AND {CHAT_OK}"""),
                      {"u": str(user_id)}).first() is not None


def _no_guests(db: Session, me: str) -> None:
    if not is_full(db, me):
        raise AppError(*GUEST_NOT_ALLOWED)


def _person(r, base: str, now: datetime) -> dict:
    badge = "DCAB staff" if r["role"] in STAFF_ROLES else "Member" if r["member_status"] == "active" else "Guest"
    sub = " · ".join(x for x in (r["member_no"], r["organization_name"]) if x) or None
    if badge == "Guest":
        sub = r["guest_phone"]  # BE-25: the number the guest typed; members' own numbers are never shown
    seen = r["last_active_at"]
    return {"id": r["id"], "name": r["name"], "badge": badge, "subtitle": sub,
            "photo_url": photo_url(r["member_id"], r["photo_storage_key"], base) if r["photo_storage_key"] else None,
            "online": bool(seen and now - seen < ONLINE_WINDOW), "last_seen_at": seen, "blocked": r["blocked"]}


def people_by_id(db: Session, me: str, ids, base: str) -> dict[str, dict]:
    ids = list({str(i) for i in ids})
    if not ids:
        return {}
    now = _now(db)
    rows = db.execute(text(PEOPLE_SQL + " WHERE uu.id = ANY(CAST(:ids AS uuid[]))"),
                      {"me": me, "ids": ids}).mappings().all()
    return {str(r["id"]): _person(r, base, now) for r in rows}


def find_people(db: Session, *, me: str, q: str | None, limit: int, base: str) -> list[dict]:
    q = (q or "").strip()
    if q and not 2 <= len(q) <= 80:
        raise AppError("validation_error", "Type 2 to 80 characters to search.", 422)
    like = like_contains(q) if q else None
    who = CHAT_OK if is_full(db, me) else GUEST_TARGET  # BE-25: guests find staff and directory members
    rows = db.execute(text(PEOPLE_SQL + """
        WHERE uu.status = 'active' AND uu.id <> :me AND """ + who + """
          AND (CAST(:like AS text) IS NULL OR uu.full_name ILIKE :like ESCAPE '\\'
               OR mm.display_name ILIKE :like ESCAPE '\\' OR v.organization ILIKE :like ESCAPE '\\'
               OR (v.id IS NOT NULL AND mm.member_no ILIKE :like ESCAPE '\\'))
        ORDER BY lower(coalesce(mm.display_name, uu.full_name)), uu.id
        LIMIT :l"""), {"me": me, "like": like, "l": limit}).mappings().all()
    now = _now(db)
    return [_person(r, base, now) for r in rows]


def set_block(db: Session, *, me: str, user_id: UUID, blocked: bool) -> dict:
    if str(user_id) == me:
        raise AppError("validation_error", "You cannot block yourself.", 422)
    if db.execute(text("SELECT 1 FROM dcab.users WHERE id = :u"), {"u": str(user_id)}).first() is None:
        raise AppError("not_found", "No such person.", 404)
    db.execute(text("""INSERT INTO dcab.chat_blocks (blocker_user_id, blocked_user_id, is_active)
                       VALUES (:me, :u, :b)
                       ON CONFLICT (blocker_user_id, blocked_user_id) DO UPDATE SET is_active = EXCLUDED.is_active"""),
               {"me": me, "u": str(user_id), "b": blocked})
    db.commit()
    return {"blocked": blocked}


def _blocked_between(db: Session, a: str, b: str) -> bool:
    return db.execute(text("""SELECT 1 FROM dcab.chat_blocks WHERE is_active
                              AND ((blocker_user_id = :a AND blocked_user_id = :b)
                                   OR (blocker_user_id = :b AND blocked_user_id = :a))"""),
                      {"a": a, "b": b}).first() is not None


# --- presence, delivery, unread -----------------------------------------------------------------------------------

def touch(db: Session, me: str) -> None:
    """Presence (at most one write per 20 s) and delivery: every chat with newer messages is delivered."""
    db.execute(text("""INSERT INTO dcab.chat_presence (user_id) VALUES (:me)
                       ON CONFLICT (user_id) DO UPDATE SET last_active_at = now()
                       WHERE dcab.chat_presence.last_active_at < now() - interval '20 seconds'"""), {"me": me})
    db.execute(text(f"""UPDATE dcab.chat_participants p SET delivered_at = now()
                        FROM dcab.chats c
                        WHERE c.id = p.chat_id AND p.user_id = :me AND p.left_at IS NULL
                          AND c.last_message_at > coalesce(p.delivered_at, {NEG})"""), {"me": me})
    db.commit()


UNREAD = f"""(SELECT count(*) FROM dcab.chat_messages m
              WHERE m.chat_id = p.chat_id AND m.sender_user_id <> p.user_id AND m.kind <> 'system'
                AND m.deleted_at IS NULL AND m.created_at > coalesce(p.last_read_at, {NEG}) AND {VIS})"""


def unread(db: Session, me: str) -> dict:
    touch(db, me)
    row = db.execute(text(f"""SELECT count(*) FILTER (WHERE n > 0) AS chats, coalesce(sum(n), 0) AS messages
                              FROM (SELECT {UNREAD} AS n FROM dcab.chat_participants p
                                    WHERE p.user_id = :me AND NOT p.muted) x"""), {"me": me}).mappings().one()
    return {"unread_chats": int(row["chats"]), "unread_messages": int(row["messages"])}


# --- chat list ----------------------------------------------------------------------------------------------------

def _preview(kind, body, deleted, att_kind, file_name) -> str:
    if deleted:
        return "This message was deleted"
    if kind == "attachment":
        label = KIND_LABEL.get(att_kind) or file_name or "File"
        return f"{label}: {body}" if body else label
    return body or ""


LIST_SQL = f"""
    SELECT p.chat_id, p.role, p.joined_at, p.left_at, p.pinned_at, p.archived_at, p.muted, p.cleared_at,
           c.kind, c.title, c.created_by, c.created_at,
           lm.id AS lm_id, lm.sender_user_id AS lm_sender, lm.kind AS lm_kind, lm.body AS lm_body,
           lm.deleted_at AS lm_deleted, lm.created_at AS lm_at, la.kind AS lm_att_kind, la.file_name AS lm_file,
           {NAME} AS lm_sender_name,
           {UNREAD} AS unread,
           (SELECT o.user_id FROM dcab.chat_participants o
            WHERE o.chat_id = p.chat_id AND o.user_id <> :me AND c.kind = 'direct' LIMIT 1) AS other_id,
           (SELECT bool_and(coalesce(o.last_read_at, {NEG}) >= lm.created_at) FROM dcab.chat_participants o
            WHERE o.chat_id = p.chat_id AND o.user_id <> :me AND o.left_at IS NULL
              AND o.joined_at <= lm.created_at) AS lm_read,
           (SELECT bool_and(coalesce(o.delivered_at, {NEG}) >= lm.created_at) FROM dcab.chat_participants o
            WHERE o.chat_id = p.chat_id AND o.user_id <> :me AND o.left_at IS NULL
              AND o.joined_at <= lm.created_at) AS lm_delivered,
           (SELECT array_agg(coalesce(tm.display_name, tu.full_name) ORDER BY tu.full_name)
            FROM dcab.chat_participants t JOIN dcab.users tu ON tu.id = t.user_id
            LEFT JOIN dcab.members tm ON tm.user_id = tu.id
            WHERE t.chat_id = p.chat_id AND t.user_id <> :me AND t.left_at IS NULL
              AND t.typing_until > now()) AS typing
    FROM dcab.chat_participants p
    JOIN dcab.chats c ON c.id = p.chat_id
    LEFT JOIN LATERAL (SELECT m.* FROM dcab.chat_messages m
                       WHERE m.chat_id = p.chat_id AND {VIS}
                       ORDER BY m.created_at DESC, m.id DESC LIMIT 1) lm ON true
    LEFT JOIN dcab.chat_attachments la ON la.id = lm.attachment_id
    LEFT JOIN dcab.users uu ON uu.id = lm.sender_user_id
    LEFT JOIN dcab.members mm ON mm.user_id = uu.id
    WHERE p.user_id = :me"""


def _status(read, delivered) -> str:
    return "read" if read else "delivered" if delivered else "sent"


def _summaries(db: Session, me: str, rows, base: str) -> list[dict]:
    people = people_by_id(db, me, [r["other_id"] for r in rows if r["other_id"]], base)
    out = []
    for r in rows:
        other = people.get(str(r["other_id"])) if r["other_id"] else None
        lm = None
        if r["lm_id"]:
            mine = str(r["lm_sender"]) == me
            lm = {"id": r["lm_id"], "sender_name": "You" if mine else r["lm_sender_name"], "mine": mine,
                  "kind": r["lm_kind"],
                  "preview": _preview(r["lm_kind"], r["lm_body"], r["lm_deleted"], r["lm_att_kind"], r["lm_file"]),
                  "created_at": r["lm_at"],
                  "status": _status(r["lm_read"], r["lm_delivered"]) if mine and r["lm_kind"] != "system" else None}
        out.append({
            "id": r["chat_id"], "kind": r["kind"],
            "title": r["title"] if r["kind"] == "group" else (other["name"] if other else "Unknown"),
            "photo_url": other["photo_url"] if other else None,
            "other_user_id": r["other_id"],
            "online": bool(other and other["online"]), "last_seen_at": other["last_seen_at"] if other else None,
            "typing": list(r["typing"] or []), "last_message": lm, "unread": int(r["unread"]),
            "pinned": r["pinned_at"] is not None, "archived": r["archived_at"] is not None, "muted": r["muted"],
            "role": r["role"], "active": r["left_at"] is None,
            "blocked": bool(other and other["blocked"]), "created_at": r["created_at"]})
    return out


def list_chats(db: Session, *, me: str, archived: bool, q: str | None, base: str) -> list[dict]:
    touch(db, me)
    q = (q or "").strip()[:80]
    like = like_contains(q) if q else None
    rows = db.execute(text(LIST_SQL + f"""
          AND (lm.id IS NOT NULL OR (c.kind = 'direct' AND c.created_by = :me AND p.cleared_at IS NULL))
          AND (p.archived_at IS NOT NULL) = :arch
          AND (CAST(:like AS text) IS NULL
               OR c.title ILIKE :like ESCAPE '\\'
               OR EXISTS (SELECT 1 FROM dcab.chat_participants o JOIN dcab.users ou ON ou.id = o.user_id
                          LEFT JOIN dcab.members om ON om.user_id = ou.id
                          WHERE o.chat_id = p.chat_id AND o.user_id <> :me AND c.kind = 'direct'
                            AND coalesce(om.display_name, ou.full_name) ILIKE :like ESCAPE '\\')
               OR EXISTS (SELECT 1 FROM dcab.chat_messages m
                          WHERE m.chat_id = p.chat_id AND m.deleted_at IS NULL AND m.kind <> 'system'
                            AND m.body ILIKE :like ESCAPE '\\' AND {VIS}))
        ORDER BY (p.pinned_at IS NOT NULL) DESC, p.pinned_at DESC, coalesce(lm.created_at, c.created_at) DESC, c.id
        LIMIT 200"""), {"me": me, "arch": archived, "like": like}).mappings().all()
    return _summaries(db, me, rows, base)


def _participant(db: Session, chat_id, me: str, lock: bool = False):
    row = db.execute(text("""SELECT p.*, c.kind, c.title FROM dcab.chat_participants p
                             JOIN dcab.chats c ON c.id = p.chat_id
                             WHERE p.chat_id = :c AND p.user_id = :me""" + (" FOR UPDATE OF p" if lock else "")),
                     {"c": str(chat_id), "me": me}).mappings().first()
    if row is None:
        raise _not_found()
    return row


def summary(db: Session, *, me: str, chat_id, base: str) -> dict:
    _participant(db, chat_id, me)
    rows = db.execute(text(LIST_SQL + " AND p.chat_id = :c"), {"me": me, "c": str(chat_id)}).mappings().all()
    return _summaries(db, me, rows, base)[0]


def detail(db: Session, *, me: str, chat_id, base: str) -> dict:
    chat = summary(db, me=me, chat_id=chat_id, base=base)
    parts = db.execute(text("""SELECT user_id, role, joined_at FROM dcab.chat_participants
                               WHERE chat_id = :c AND left_at IS NULL ORDER BY role, joined_at"""),
                       {"c": str(chat_id)}).mappings().all()
    people = people_by_id(db, me, [p["user_id"] for p in parts], base)
    return {"chat": chat, "participants": [{"person": people[str(p["user_id"])], "role": p["role"],
                                            "joined_at": p["joined_at"]} for p in parts if str(p["user_id"]) in people]}


# --- opening chats and groups -------------------------------------------------------------------------------------

def _active_users(db: Session, ids, who: str = CHAT_OK) -> list[str]:
    ids = list(dict.fromkeys(_ids(ids)))
    found = set(_ids(db.execute(text(f"""SELECT uu.id FROM dcab.users uu LEFT JOIN dcab.members mm ON mm.user_id = uu.id
                                         LEFT JOIN dcab.member_directory_v v ON v.id = mm.id
                                         WHERE uu.id = ANY(CAST(:ids AS uuid[])) AND uu.status = 'active'
                                           AND {who}"""),
                                {"ids": ids}).scalars().all()))
    missing = [i for i in ids if i not in found]
    if missing:
        raise AppError("validation_error", "Some of these people cannot be found.", 422, {"user_ids": missing})
    return ids


def _system(db: Session, chat_id, actor: str, body: str) -> None:
    db.execute(text("""INSERT INTO dcab.chat_messages (chat_id, sender_user_id, kind, body)
                       VALUES (:c, :me, 'system', :b)"""), {"c": str(chat_id), "me": actor, "b": body[:4000]})
    db.execute(text("UPDATE dcab.chats SET last_message_at = now() WHERE id = :c"), {"c": str(chat_id)})


def _names(db: Session, ids) -> list[str]:
    return list(db.execute(text("""SELECT coalesce(mm.display_name, uu.full_name) FROM dcab.users uu
                                   LEFT JOIN dcab.members mm ON mm.user_id = uu.id
                                   WHERE uu.id = ANY(CAST(:ids AS uuid[])) ORDER BY 1"""),
                           {"ids": _ids(ids)}).scalars().all())


def open_direct(db: Session, *, me: str, user_id: UUID, base: str) -> dict:
    other = str(user_id)
    if other == me:
        raise AppError("validation_error", "You cannot start a chat with yourself.", 422)
    if is_full(db, me):
        _active_users(db, [other], ANY_ACTIVE)  # BE-25: full people may reply to guests
    else:
        _active_users(db, [other], GUEST_TARGET)
        if db.execute(text("SELECT 1 FROM dcab.chats WHERE direct_key = :k"),
                      {"k": f"{min(me, other)}:{max(me, other)}"}).first() is None:
            ratelimit.hit("chat_guest_new", me, 10, 3600)
    key = f"{min(me, other)}:{max(me, other)}"
    cid = db.execute(text("""INSERT INTO dcab.chats (kind, direct_key, created_by) VALUES ('direct', :k, :me)
                             ON CONFLICT (direct_key) DO NOTHING RETURNING id"""), {"k": key, "me": me}).scalar()
    if cid is None:
        cid = db.execute(text("SELECT id FROM dcab.chats WHERE direct_key = :k"), {"k": key}).scalar_one()
    db.execute(text("""INSERT INTO dcab.chat_participants (chat_id, user_id, role) VALUES (:c, :a, 'member'), (:c, :b, 'member')
                       ON CONFLICT (chat_id, user_id) DO NOTHING"""), {"c": cid, "a": me, "b": other})
    # Opening a chat I deleted brings it back (empty until a new message).
    db.commit()
    return summary(db, me=me, chat_id=cid, base=base)


def create_group(db: Session, *, me: str, title: str, user_ids, base: str) -> dict:
    _no_guests(db, me)
    title = title.strip()
    if not title:
        raise AppError("validation_error", "Give the group a name.", 422)
    others = [u for u in _active_users(db, user_ids) if u != me]
    if not others:
        raise AppError("validation_error", "Add at least one other person.", 422)
    if len(others) + 1 > GROUP_MAX:
        raise AppError("validation_error", f"A group can have at most {GROUP_MAX} people.", 422)
    cid = db.execute(text("INSERT INTO dcab.chats (kind, title, created_by) VALUES ('group', :t, :me) RETURNING id"),
                     {"t": title, "me": me}).scalar_one()
    db.execute(text("INSERT INTO dcab.chat_participants (chat_id, user_id, role) VALUES (:c, :me, 'admin')"),
               {"c": cid, "me": me})
    for u in others:
        db.execute(text("""INSERT INTO dcab.chat_participants (chat_id, user_id, role, added_by)
                           VALUES (:c, :u, 'member', :me)"""), {"c": cid, "u": u, "me": me})
    me_name = _names(db, [me])[0]
    _system(db, cid, me, f'{me_name} created the group "{title}" and added {", ".join(_names(db, others))}')
    db.commit()
    return summary(db, me=me, chat_id=cid, base=base)


def _group_admin(db: Session, chat_id, me: str):
    p = _participant(db, chat_id, me, lock=True)
    if p["kind"] != "group":
        raise AppError("validation_error", "This works only in groups.", 422)
    if p["left_at"] is not None or p["role"] != "admin":
        raise AppError("forbidden", "Only group admins can do this.", 403)
    return p


def rename(db: Session, *, me: str, chat_id, title: str, base: str) -> dict:
    _group_admin(db, chat_id, me)
    title = title.strip()
    if not title:
        raise AppError("validation_error", "Give the group a name.", 422)
    db.execute(text("UPDATE dcab.chats SET title = :t WHERE id = :c"), {"t": title, "c": str(chat_id)})
    _system(db, chat_id, me, f'{_names(db, [me])[0]} changed the group name to "{title}"')
    db.commit()
    return summary(db, me=me, chat_id=chat_id, base=base)


def add_people(db: Session, *, me: str, chat_id, user_ids, base: str) -> dict:
    _group_admin(db, chat_id, me)
    ids = [u for u in _active_users(db, user_ids) if u != me]
    current = set(_ids(db.execute(text("SELECT user_id FROM dcab.chat_participants WHERE chat_id = :c AND left_at IS NULL"),
                                  {"c": str(chat_id)}).scalars().all()))
    new = [u for u in ids if u not in current]
    if not new:
        raise AppError("validation_error", "These people are already in the group.", 422)
    if len(current) + len(new) > GROUP_MAX:
        raise AppError("validation_error", f"A group can have at most {GROUP_MAX} people.", 422)
    for u in new:
        db.execute(text("""INSERT INTO dcab.chat_participants (chat_id, user_id, role, added_by) VALUES (:c, :u, 'member', :me)
                           ON CONFLICT (chat_id, user_id) DO UPDATE
                           SET left_at = NULL, joined_at = now(), role = 'member', added_by = :me, cleared_at = NULL,
                               last_read_at = NULL, delivered_at = NULL, archived_at = NULL, pinned_at = NULL"""),
                   {"c": str(chat_id), "u": u, "me": me})
    _system(db, chat_id, me, f"{_names(db, [me])[0]} added {', '.join(_names(db, new))}")
    db.commit()
    return detail(db, me=me, chat_id=chat_id, base=base)


def remove_person(db: Session, *, me: str, chat_id, user_id: UUID, base: str) -> dict:
    _group_admin(db, chat_id, me)
    if str(user_id) == me:
        raise AppError("validation_error", "Use Exit group to leave.", 422)
    n = db.execute(text("""UPDATE dcab.chat_participants SET left_at = now(), typing_until = NULL
                           WHERE chat_id = :c AND user_id = :u AND left_at IS NULL"""),
                   {"c": str(chat_id), "u": str(user_id)}).rowcount
    if not n:
        raise AppError("not_found", "This person is not in the group.", 404)
    _system(db, chat_id, me, f"{_names(db, [me])[0]} removed {_names(db, [user_id])[0]}")
    db.commit()
    return detail(db, me=me, chat_id=chat_id, base=base)


def set_role(db: Session, *, me: str, chat_id, user_id: UUID, role: str, base: str) -> dict:
    _group_admin(db, chat_id, me)
    if str(user_id) == me and role != "admin":
        admins = db.execute(text("""SELECT count(*) FROM dcab.chat_participants
                                    WHERE chat_id = :c AND role = 'admin' AND left_at IS NULL"""),
                            {"c": str(chat_id)}).scalar_one()
        if admins < 2:
            raise AppError("validation_error", "Make someone else an admin first.", 422)
    n = db.execute(text("""UPDATE dcab.chat_participants SET role = :r
                           WHERE chat_id = :c AND user_id = :u AND left_at IS NULL"""),
                   {"r": role, "c": str(chat_id), "u": str(user_id)}).rowcount
    if not n:
        raise AppError("not_found", "This person is not in the group.", 404)
    db.commit()
    return detail(db, me=me, chat_id=chat_id, base=base)


def leave(db: Session, *, me: str, chat_id, base: str) -> dict:
    p = _participant(db, chat_id, me, lock=True)
    if p["kind"] != "group":
        raise AppError("validation_error", "Only groups can be left. Use Delete chat instead.", 422)
    if p["left_at"] is not None:
        raise AppError("validation_error", "You already left this group.", 422)
    _system(db, chat_id, me, f"{_names(db, [me])[0]} left")
    db.execute(text("""UPDATE dcab.chat_participants SET left_at = now(), typing_until = NULL, role = 'member'
                       WHERE chat_id = :c AND user_id = :me"""), {"c": str(chat_id), "me": me})
    # The group keeps an admin: the longest-standing person becomes admin when the last admin leaves.
    db.execute(text("""UPDATE dcab.chat_participants SET role = 'admin'
                       WHERE id = (SELECT id FROM dcab.chat_participants
                                   WHERE chat_id = :c AND left_at IS NULL ORDER BY joined_at, id LIMIT 1)
                         AND NOT EXISTS (SELECT 1 FROM dcab.chat_participants
                                         WHERE chat_id = :c AND left_at IS NULL AND role = 'admin')"""),
               {"c": str(chat_id)})
    db.commit()
    return summary(db, me=me, chat_id=chat_id, base=base)


def settings(db: Session, *, me: str, chat_id, pinned, archived, muted, base: str) -> dict:
    _participant(db, chat_id, me, lock=True)
    sets = []
    if pinned is not None:
        sets.append("pinned_at = " + ("coalesce(pinned_at, now())" if pinned else "NULL"))
    if archived is not None:
        sets.append("archived_at = " + ("coalesce(archived_at, now())" if archived else "NULL"))
        if archived:
            sets.append("pinned_at = NULL")
    if muted is not None:
        sets.append("muted = :muted")
    if sets:
        db.execute(text(f"UPDATE dcab.chat_participants SET {', '.join(sets)} WHERE chat_id = :c AND user_id = :me"),
                   {"c": str(chat_id), "me": me, "muted": muted})
        db.commit()
    return summary(db, me=me, chat_id=chat_id, base=base)


def delete_for_me(db: Session, *, me: str, chat_id) -> None:
    _participant(db, chat_id, me, lock=True)
    db.execute(text("""UPDATE dcab.chat_participants
                       SET cleared_at = now(), last_read_at = now(), pinned_at = NULL, archived_at = NULL
                       WHERE chat_id = :c AND user_id = :me"""), {"c": str(chat_id), "me": me})
    db.commit()


def mark_read(db: Session, *, me: str, chat_id) -> None:
    _participant(db, chat_id, me)
    db.execute(text("""UPDATE dcab.chat_participants
                       SET last_read_at = now(), delivered_at = now()
                       WHERE chat_id = :c AND user_id = :me"""), {"c": str(chat_id), "me": me})
    db.commit()


def typing(db: Session, *, me: str, chat_id) -> None:
    p = _participant(db, chat_id, me)
    if p["left_at"] is None:
        db.execute(text("""UPDATE dcab.chat_participants SET typing_until = now() + interval '6 seconds'
                           WHERE chat_id = :c AND user_id = :me"""), {"c": str(chat_id), "me": me})
        db.commit()


# --- messages -----------------------------------------------------------------------------------------------------

MSG_SQL = f"""
    SELECT m.id, m.chat_id, m.sender_user_id, m.kind, m.body, m.forwarded, m.edited_at, m.deleted_at,
           m.created_at, m.updated_at, {NAME} AS sender_name,
           a.id AS a_id, a.kind AS a_kind, a.content_type AS a_type, a.file_name AS a_name, a.size_bytes AS a_size,
           a.width AS a_w, a.height AS a_h,
           r.id AS r_id, r.kind AS r_kind, r.body AS r_body, r.deleted_at AS r_deleted,
           ra.kind AS r_att_kind, ra.file_name AS r_file, coalesce(rm.display_name, ru.full_name) AS r_sender
    FROM dcab.chat_messages m
    JOIN dcab.chat_participants p ON p.chat_id = m.chat_id AND p.user_id = :me
    JOIN dcab.users uu ON uu.id = m.sender_user_id
    LEFT JOIN dcab.members mm ON mm.user_id = uu.id
    LEFT JOIN dcab.chat_attachments a ON a.id = m.attachment_id
    LEFT JOIN dcab.chat_messages r ON r.id = m.reply_to_id
    LEFT JOIN dcab.chat_attachments ra ON ra.id = r.attachment_id
    LEFT JOIN dcab.users ru ON ru.id = r.sender_user_id
    LEFT JOIN dcab.members rm ON rm.user_id = ru.id
    WHERE m.chat_id = :c AND {VIS}"""


def file_url(attachment_id, base: str) -> str:
    return f"{base.rstrip('/')}/v1/chat/files/{attachment_id}"


def _receipts(db: Session, chat_id, me: str) -> list[dict]:
    return [dict(r) for r in db.execute(text("""SELECT user_id, joined_at, delivered_at, last_read_at
                                                FROM dcab.chat_participants
                                                WHERE chat_id = :c AND user_id <> :me AND left_at IS NULL"""),
                                        {"c": str(chat_id), "me": me}).mappings().all()]


def _message_status(created_at, receipts) -> str:
    others = [r for r in receipts if r["joined_at"] <= created_at]
    if not others:
        return "sent"
    if all(r["last_read_at"] and r["last_read_at"] >= created_at for r in others):
        return "read"
    if all(r["delivered_at"] and r["delivered_at"] >= created_at for r in others):
        return "delivered"
    return "sent"


def _messages_out(db: Session, me: str, rows, receipts, base: str) -> list[dict]:
    ids = _ids(r["id"] for r in rows)
    reactions: dict[str, list] = {}
    if ids:
        for r in db.execute(text("""SELECT message_id, emoji, count(*) AS n, bool_or(user_id = :me) AS mine
                                    FROM dcab.chat_reactions
                                    WHERE message_id = ANY(CAST(:ids AS uuid[])) AND emoji IS NOT NULL
                                    GROUP BY message_id, emoji ORDER BY min(updated_at)"""),
                              {"me": me, "ids": ids}).mappings().all():
            reactions.setdefault(str(r["message_id"]), []).append(
                {"emoji": r["emoji"], "count": int(r["n"]), "mine": r["mine"]})
    out = []
    for r in rows:
        mine = str(r["sender_user_id"]) == me
        deleted = r["deleted_at"] is not None
        att = None
        if r["a_id"] and not deleted:
            att = {"id": r["a_id"], "kind": r["a_kind"], "content_type": r["a_type"], "file_name": r["a_name"],
                   "size_bytes": r["a_size"], "width": r["a_w"], "height": r["a_h"], "url": file_url(r["a_id"], base)}
        reply = None
        if r["r_id"]:
            reply = {"id": r["r_id"], "sender_name": r["r_sender"], "kind": r["r_kind"],
                     "preview": _preview(r["r_kind"], r["r_body"], r["r_deleted"], r["r_att_kind"], r["r_file"])[:200]}
        out.append({"id": r["id"], "chat_id": r["chat_id"], "sender_id": r["sender_user_id"],
                    "sender_name": r["sender_name"], "mine": mine, "kind": r["kind"],
                    "body": None if deleted else r["body"], "attachment": att, "reply_to": reply,
                    "forwarded": r["forwarded"], "edited": r["edited_at"] is not None, "deleted": deleted,
                    "reactions": [] if deleted else reactions.get(str(r["id"]), []),
                    "status": _message_status(r["created_at"], receipts) if mine and r["kind"] != "system" else None,
                    "created_at": r["created_at"], "updated_at": r["updated_at"]})
    return out


def messages(db: Session, *, me: str, chat_id, before: str | None, since: datetime | None, q: str | None, limit: int,
             base: str) -> dict:
    _participant(db, chat_id, me)
    touch(db, me)
    now = _now(db)
    p = {"me": me, "c": str(chat_id), "l": limit + 1}
    nxt = None
    if since is not None:
        if since.tzinfo is None:
            since = since.replace(tzinfo=timezone.utc)
        rows = db.execute(text(MSG_SQL + " AND m.updated_at > :since ORDER BY m.created_at, m.id LIMIT 500"),
                          {**p, "since": since}).mappings().all()
    elif q and q.strip():
        rows = db.execute(text(MSG_SQL + """ AND m.deleted_at IS NULL AND m.kind <> 'system'
                                             AND m.body ILIKE :like ESCAPE '\\'
                                           ORDER BY m.created_at DESC, m.id DESC LIMIT :l"""),
                          {**p, "like": like_contains(q.strip()[:80])}).mappings().all()
        rows = list(reversed(rows[:limit]))
    else:
        cond = ""
        if before:
            t, i = decode_cursor(before)
            cond = " AND (m.created_at, m.id) < (CAST(:t AS timestamptz), CAST(:i AS uuid))"
            p.update({"t": t, "i": str(i)})
        rows = db.execute(text(MSG_SQL + cond + " ORDER BY m.created_at DESC, m.id DESC LIMIT :l"), p).mappings().all()
        if len(rows) > limit:
            rows = rows[:limit]
            nxt = encode_cursor(rows[-1]["created_at"], rows[-1]["id"])
        rows = list(reversed(rows))
    receipts = _receipts(db, chat_id, me)
    typing_names = db.execute(text("""SELECT coalesce(mm.display_name, uu.full_name) FROM dcab.chat_participants t
                                      JOIN dcab.users uu ON uu.id = t.user_id
                                      LEFT JOIN dcab.members mm ON mm.user_id = uu.id
                                      WHERE t.chat_id = :c AND t.user_id <> :me AND t.left_at IS NULL
                                        AND t.typing_until > now() ORDER BY 1"""),
                              {"c": str(chat_id), "me": me}).scalars().all()
    return {"items": _messages_out(db, me, rows, receipts, base), "receipts": receipts, "typing": list(typing_names),
            "next_since": now - SINCE_OVERLAP, "next_cursor": nxt}


def _one_message(db: Session, me: str, chat_id, message_id, base: str) -> dict:
    rows = db.execute(text(MSG_SQL + " AND m.id = :m"), {"me": me, "c": str(chat_id), "m": str(message_id)}).mappings().all()
    if not rows:
        raise AppError("not_found", "No such message.", 404)
    return _messages_out(db, me, rows, _receipts(db, chat_id, me), base)[0]


def _can_send(db: Session, p, me: str) -> None:
    if p["left_at"] is not None:
        raise AppError("forbidden", "You can't send messages to this group because you're no longer a participant.", 403)
    if p["kind"] == "direct":
        other = db.execute(text("SELECT user_id FROM dcab.chat_participants WHERE chat_id = :c AND user_id <> :me"),
                           {"c": str(p["chat_id"]), "me": me}).scalar()
        if other is None or _blocked_between(db, me, str(other)):
            raise AppError("blocked", "You can't send messages in this chat. Unblock the person to continue.", 403)
        status = db.execute(text("SELECT status FROM dcab.users WHERE id = :u"), {"u": str(other)}).scalar()
        if status != "active":
            raise AppError("forbidden", "This person can no longer receive messages.", 403)


def _insert_message(db: Session, *, chat_id, me: str, kind: str, body, attachment_id, reply_to_id,
                    forwarded: bool = False):
    mid = db.execute(text("""INSERT INTO dcab.chat_messages (chat_id, sender_user_id, kind, body, attachment_id,
                                                             reply_to_id, forwarded)
                             VALUES (:c, :me, :k, :b, :a, :r, :f) RETURNING id"""),
                     {"c": str(chat_id), "me": me, "k": kind, "b": body, "a": attachment_id, "r": reply_to_id,
                      "f": forwarded}).scalar_one()
    db.execute(text("UPDATE dcab.chats SET last_message_at = now() WHERE id = :c"), {"c": str(chat_id)})
    db.execute(text("""UPDATE dcab.chat_participants SET last_read_at = now(), delivered_at = now(), typing_until = NULL
                       WHERE chat_id = :c AND user_id = :me"""), {"c": str(chat_id), "me": me})
    return mid


def send(db: Session, *, me: str, chat_id, body, attachment_id, reply_to_id, base: str) -> dict:
    p = _participant(db, chat_id, me)
    _can_send(db, p, me)
    ratelimit.hit("chat_send", me, 60, 60)
    if not is_full(db, me):
        ratelimit.hit("chat_guest_send", me, 20, 60)  # BE-25
        if attachment_id is not None:
            raise AppError(*GUEST_NOT_ALLOWED)
    body = (body or "").strip() or None
    if body is None and attachment_id is None:
        raise AppError("validation_error", "Type a message or attach a file.", 422)
    if attachment_id is not None:
        att = db.execute(text("SELECT uploaded_by FROM dcab.chat_attachments WHERE id = :a"),
                         {"a": str(attachment_id)}).scalar()
        if att is None or str(att) != me:
            raise AppError("not_found", "No such file.", 404)
        attachment_id = str(attachment_id)
    if reply_to_id is not None:
        ok = db.execute(text(f"""SELECT 1 FROM dcab.chat_messages m JOIN dcab.chat_participants p
                                 ON p.chat_id = m.chat_id AND p.user_id = :me
                                 WHERE m.id = :r AND m.chat_id = :c AND m.kind <> 'system' AND {VIS}"""),
                        {"me": me, "r": str(reply_to_id), "c": str(chat_id)}).first()
        if ok is None:
            raise AppError("not_found", "No such message.", 404)
        reply_to_id = str(reply_to_id)
    mid = _insert_message(db, chat_id=chat_id, me=me, kind="attachment" if attachment_id else "text", body=body,
                          attachment_id=attachment_id, reply_to_id=reply_to_id)
    db.commit()
    return _one_message(db, me, chat_id, mid, base)


def _own_message(db: Session, me: str, chat_id, message_id, lock=True):
    row = db.execute(text(f"""SELECT m.* FROM dcab.chat_messages m JOIN dcab.chat_participants p
                              ON p.chat_id = m.chat_id AND p.user_id = :me
                              WHERE m.id = :m AND m.chat_id = :c AND {VIS}""" + (" FOR UPDATE OF m" if lock else "")),
                     {"me": me, "m": str(message_id), "c": str(chat_id)}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such message.", 404)
    return row


def edit(db: Session, *, me: str, chat_id, message_id, body: str, base: str) -> dict:
    p = _participant(db, chat_id, me)
    m = _own_message(db, me, chat_id, message_id)
    if str(m["sender_user_id"]) != me or m["kind"] != "text" or m["deleted_at"] is not None:
        raise AppError("forbidden", "You can edit only your own text messages.", 403)
    if p["left_at"] is not None:
        raise AppError("forbidden", "You are no longer in this group.", 403)
    if _now(db) - m["created_at"] > EDIT_WINDOW:
        raise AppError("too_late", "Messages can be edited for 15 minutes after sending.", 409)
    body = body.strip()
    if not body:
        raise AppError("validation_error", "Type a message.", 422)
    db.execute(text("UPDATE dcab.chat_messages SET body = :b, edited_at = now() WHERE id = :m"),
               {"b": body, "m": str(message_id)})
    db.commit()
    return _one_message(db, me, chat_id, message_id, base)


def delete_for_everyone(db: Session, *, me: str, chat_id, message_id, base: str) -> dict:
    m = _own_message(db, me, chat_id, message_id)
    if str(m["sender_user_id"]) != me or m["kind"] == "system":
        raise AppError("forbidden", "You can delete only your own messages.", 403)
    if m["deleted_at"] is None:
        if _now(db) - m["created_at"] > DELETE_WINDOW:
            raise AppError("too_late", "Messages can be deleted for everyone for 48 hours after sending.", 409)
        db.execute(text("""UPDATE dcab.chat_messages SET deleted_at = now(), body = NULL, attachment_id = NULL
                           WHERE id = :m"""), {"m": str(message_id)})
        db.commit()
    return _one_message(db, me, chat_id, message_id, base)


def react(db: Session, *, me: str, chat_id, message_id, emoji, base: str) -> dict:
    p = _participant(db, chat_id, me)
    if p["left_at"] is not None:
        raise AppError("forbidden", "You are no longer in this group.", 403)
    m = _own_message(db, me, chat_id, message_id)
    if m["deleted_at"] is not None or m["kind"] == "system":
        raise AppError("validation_error", "You cannot react to this message.", 422)
    db.execute(text("""INSERT INTO dcab.chat_reactions (message_id, user_id, emoji) VALUES (:m, :me, :e)
                       ON CONFLICT (message_id, user_id) DO UPDATE SET emoji = EXCLUDED.emoji"""),
               {"m": str(message_id), "me": me, "e": emoji})
    # The poll picks up reaction changes through the message's updated_at.
    db.execute(text("UPDATE dcab.chat_messages SET forwarded = forwarded WHERE id = :m"), {"m": str(message_id)})
    db.commit()
    return _one_message(db, me, chat_id, message_id, base)


def forward(db: Session, *, me: str, chat_id, message_id, chat_ids, base: str) -> list[dict]:
    _no_guests(db, me)
    m = _own_message(db, me, chat_id, message_id, lock=False)
    if m["deleted_at"] is not None or m["kind"] == "system":
        raise AppError("validation_error", "This message cannot be forwarded.", 422)
    ratelimit.hit("chat_send", me, 60, 60)
    out = []
    for target in dict.fromkeys(_ids(chat_ids)):
        p = _participant(db, target, me)
        _can_send(db, p, me)
        mid = _insert_message(db, chat_id=target, me=me, kind=m["kind"], body=m["body"],
                              attachment_id=str(m["attachment_id"]) if m["attachment_id"] else None,
                              reply_to_id=None, forwarded=True)
        out.append((target, mid))
    db.commit()
    return [_one_message(db, me, t, mid, base) for t, mid in out]


# --- files --------------------------------------------------------------------------------------------------------

def upload(db: Session, *, me: str, fileobj, filename: str | None, voice: bool, base: str) -> dict:
    _no_guests(db, me)
    ratelimit.hit("chat_upload", me, 20, 60)
    name = safe_name(filename)
    year = db.execute(text("SELECT extract(year FROM now() AT TIME ZONE 'Asia/Dhaka')::int")).scalar_one()
    stored, kind = storage.save_chat_file(fileobj, f"private/chat/{year}", name, voice=voice)
    if voice:
        name = f"Voice message.{storage.CHAT_EXT[stored.content_type]}"
    elif kind == "image":
        stem = name.rsplit(".", 1)[0] if "." in name else name
        name = f"{stem[:190]}.{storage.CHAT_EXT[stored.content_type]}"
    aid = db.execute(text("""INSERT INTO dcab.chat_attachments (uploaded_by, storage_key, kind, content_type, file_name,
                                                                size_bytes, sha256, width, height)
                             VALUES (:me, :k, :kind, :ct, :n, :s, :h, :w, :hh) RETURNING id"""),
                     {"me": me, "k": stored.key, "kind": kind, "ct": stored.content_type, "n": name,
                      "s": stored.size_bytes, "h": stored.sha256, "w": stored.width, "hh": stored.height}).scalar_one()
    db.commit()
    return {"id": aid, "kind": kind, "content_type": stored.content_type, "file_name": name,
            "size_bytes": stored.size_bytes, "width": stored.width, "height": stored.height,
            "url": file_url(aid, base)}


def file_for(db: Session, *, me: str, attachment_id) -> dict:
    """The file when I uploaded it or it is in a message I can see; otherwise 404."""
    row = db.execute(text(f"""SELECT a.storage_key, a.content_type, a.kind, a.file_name FROM dcab.chat_attachments a
                              WHERE a.id = :a AND (a.uploaded_by = :me OR EXISTS (
                                SELECT 1 FROM dcab.chat_messages m
                                JOIN dcab.chat_participants p ON p.chat_id = m.chat_id AND p.user_id = :me
                                WHERE m.attachment_id = a.id AND m.deleted_at IS NULL AND {VIS}))"""),
                     {"a": str(attachment_id), "me": me}).mappings().first()
    if row is None:
        raise AppError("not_found", "No such file.", 404)
    return dict(row)


# --- BE-25 guests -------------------------------------------------------------------------------------------------

GUEST_DOMAIN = "@guest.invalid"


def start_guest(db: Session, *, full_name: str, phone: str, ip, user_agent: str | None) -> tuple[dict, str]:
    """A new guest account (no password anyone knows, never mailed) with a normal session. Every start is a
    new guest: the phone is never used to find an earlier one. Returns ({guest, name}, session token)."""
    import secrets

    from ..core.auth import SESSION_DAYS
    from ..core.security import hash_password, new_token, token_hash
    from .audit import write_audit
    email = f"guest-{secrets.token_hex(12)}{GUEST_DOMAIN}"
    uid = db.execute(text("""INSERT INTO dcab.users (email, full_name, password_hash, role, status, email_verified_at)
                             VALUES (:e, :n, :h, 'member', 'active', now()) RETURNING id"""),
                     {"e": email, "n": full_name, "h": hash_password(new_token())}).scalar_one()
    db.execute(text("INSERT INTO dcab.chat_guests (user_id, phone, ip) VALUES (:u, :p, CAST(:ip AS inet))"),
               {"u": uid, "p": phone, "ip": ip})
    token = new_token()
    db.execute(text("""INSERT INTO dcab.user_sessions (user_id, token_hash, expires_at, last_seen_at, ip, user_agent)
                       VALUES (:u, :h, now() + make_interval(days => :d), now(), CAST(:ip AS inet), :ua)"""),
               {"u": uid, "h": token_hash(token), "d": SESSION_DAYS, "ip": ip, "ua": (user_agent or "")[:500] or None})
    write_audit(db, "chat.guest_started", "Guest started chatting from the website", uid, "member", ip)
    db.commit()
    return {"guest": True, "name": full_name}, token


def me_out(db: Session, user) -> dict:
    return {"guest": not is_full(db, user.id), "name": user.full_name}
