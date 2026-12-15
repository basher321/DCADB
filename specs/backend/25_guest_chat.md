# BE-25 Chat without login (guests)

Why: the owner asked (2026-12-15) that anyone can chat with members in the
website's internal chat (Chats tab) without logging in, "like WhatsApp", for
all members listed in the directory, and with no code check ("no need any
code"). This reverses BE-21 (members and staff only) for one-to-one chats.
Nothing else in the software is added or removed.

Scope: db/migrations/0034_chat_guests.sql; db/tests/21_chat_guests/;
api/app/services/chat_service.py; api/app/api/chat.py;
api/app/schemas/chat.py; api/app/api/assistant.py (WhatsApp stays members
only); api/app/services/outbox_sender.py (guest addresses never mailed);
api/tests/test_chat_guests.py (new), api/tests/test_chat.py where BE-21
changes; web/src/components/messenger.tsx. No new package.

## Who is who
- Full: an active account whose role is staff (content_editor, finance,
  admin, super_admin) or who has an active member record (BE-21 rule).
- Guest: any other active account: a guest started from the Chats tab
  (no login) or a registered account without active membership.
- may_chat: every active account (BE-21's 403 chat_members_only is gone).

## Starting as a guest: POST /v1/chat/guest {full_name, phone}
- Only when signed out (signed in: 409 already_signed_in). 5 starts per hour
  per IP (429). full_name 2-80 characters; phone a Bangladesh mobile
  (normalised to +8801XXXXXXXXX). No code, no password, no email.
- Every start makes a new guest: a users row (email
  guest-<random>@guest.invalid, never mailed; a random unknown argon2id
  password; role member; status active; email_verified_at now) and a
  dcab.chat_guests row (user_id, phone, ip). The phone is not unique and is
  never used to find an existing guest, so typing someone's number never
  opens their chats.
- A normal 7-day session (SESSION_DAYS) and cookie, as at login; audit row
  chat.guest_started (actor the new guest, no phone in the details).
- Response {guest: true, name}.

## What a guest can do (everything else as BE-17)
- People search lists only staff and active members in the public member
  directory (member_directory_v). Full people's search is unchanged (full
  people only; guests are never listed).
- Open direct chats with those people (10 new chats per hour per guest,
  429), send and edit text, reply, react, read, typing, delete for me,
  block. 20 messages per minute per guest.
- Not: groups (create or be added: 403 guest_not_allowed / 422), file and
  voice uploads (403 guest_not_allowed), forwarding (403 guest_not_allowed).
- A full person can reply in any chat a guest opened, and block the guest.
- GET /v1/chat/me -> {guest: bool, name}.

## How guests look to others
- Person badge "Guest"; subtitle the phone the guest typed (from
  chat_guests; registered accounts without membership have no subtitle).
  Members' and staff's email and phone are still never returned.

## Unchanged
- WhatsApp support numbers (BE-23) stay for full people only.
- Staff see guest accounts on the Users page and can suspend them (a
  suspended account cannot chat or receive messages, as before).

## Database (DB-25, migration 0034)
dcab.chat_guests: id, user_id (FK users, unique), phone text CHECK
'^\+8801[3-9][0-9]{8}$', ip inet null, created_at. App: SELECT, INSERT (no
UPDATE needed but default privileges give it), no DELETE: _guard_truncate and
_guard_owner_only.

Tests: db 21_chat_guests (columns, phone check, unique user, app cannot
delete or truncate). api: start as guest (cookie, chats, me), signed-in 409,
bad phone 422, IP limit 429; two starts with one phone are two guests; guest
people search lists staff and directory members only (not hidden members,
not other guests); guest opens direct and sends; member sees badge Guest with
the phone and replies; guest cannot create groups, upload or forward; guest
cannot be added to a group; new-chat limit; members' search never lists
guests; registered non-member now chats as guest; WhatsApp endpoint gives
guests nothing.
