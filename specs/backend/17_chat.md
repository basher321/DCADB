# BE-17 Chats: people in the database message each other (DB-23)

Why: the owner asked (2026-12-01) for a chat tool on the website so that the
people in the database can chat with each other and share files (upload and
download), with the usual WhatsApp chat features, next to the AI assistant
as a second tab, with a modern (generative-style) UI. Nothing else in the
software is added or removed.

Scope: db/migrations/0028_chat.sql; db/tests/18_chat/;
api/app/core/storage.py (additive: save_chat_file, optional max_side for
_clean_image); api/app/schemas/chat.py, api/app/services/chat_service.py,
api/app/api/chat.py (new); api/app/main.py (include the router);
api/tests/test_chat.py (new); web/src/components/chat.tsx (two tabs),
web/src/components/messenger.tsx (new), web/src/app/globals.css (chat
styles). No new package.

Host facts that shape it: the API runs under Passenger (WSGI, no
websockets), so the browser polls: the open chat every 3 s, the chat list
every 6 s while the Chats tab is open, the unread badge every 30 s
otherwise (only when signed in, paused while the page is hidden).

## Who
Anyone signed in (an active account: members, applicants with an account,
staff). Signed-out visitors see "Sign in to chat" in the Chats tab. People
are found by name; a person is shown with name, "DCAB staff" for staff
roles, member number and organisation for active members, the directory
photo when the member is visible in the public directory. Email and phone
are never shown or returned.

## Features
1. Direct chats (one per pair of people) and group chats (name, up to 256
   people; the creator is group admin; admins rename, add, remove and make
   admins; anyone can leave; system lines record these).
2. Messages: text (up to 4000 characters), files, voice notes, reply to a
   message (quoted), forward to other chats ("Forwarded"), edit own text
   within 15 minutes ("edited"), delete own message for everyone within
   48 hours ("This message was deleted"; text and file link removed),
   one emoji reaction per person per message (change or remove).
3. Ticks: sent; delivered (every other participant's app fetched it); read
   (every other participant opened the chat after it). Kept per participant
   (delivered_at, last_read_at), not per message.
4. Typing indicator ("typing..."), online / last seen (active in the chat
   tool within 60 s = online).
5. Chat list: last message, time, unread count, pinned first, archive,
   mute, search by name or message text; search inside a chat.
6. Delete chat (for me): hides the chat and its earlier messages for me; it
   comes back when a new message arrives. Block / unblock a person: no
   direct messages either way while blocked; groups unaffected.
7. Files: pictures (JPEG, PNG, WebP, GIF, BMP, TIFF; re-saved without
   metadata, at most 2000 px), PDF (scripts switched off as BE-15), Word,
   Excel and PowerPoint (.docx .xlsx .pptx, checked as ZIP with the right
   inner part, macros refused), plain text and CSV (UTF-8, no NUL), audio
   and voice notes (WebM/Ogg/MP4 audio/MP3/WAV), MP4 video. Up to
   CHAT_UPLOAD_MAX_BYTES (default 16 MB). Pictures, audio and video are
   served inline (nosniff, CSP sandbox), every other file as a download.
   A file is readable only by people in a chat that holds a message with it
   (not deleted, not before their own "delete chat"). Stored under
   private/chat/<yyyy>/<uuid>.<ext>; never deleted by the app.

## API (/v1/chat, signed in; errors in the usual shape)
- GET  /people?q=&limit=            find people (q 2..80 chars; empty q = first 30 by name)
- GET  /unread                      {unread_chats, unread_messages}; marks delivered, presence
- GET  /chats?archived=&q=          my chat list
- POST /chats/direct {user_id}      open (or create) the direct chat
- POST /chats/group {title, user_ids}
- GET  /chats/{id}                  chat with participants
- PATCH /chats/{id} {title}         group admin
- POST /chats/{id}/participants {user_ids}            group admin
- POST /chats/{id}/participants/{user_id}/remove      group admin
- POST /chats/{id}/participants/{user_id}/role {role} group admin
- POST /chats/{id}/leave
- PUT  /chats/{id}/settings {pinned, archived, muted}
- POST /chats/{id}/delete           delete chat for me
- GET  /chats/{id}/messages?before=&since=&q=&limit=
       {items, receipts, typing, server_time, next_cursor}
- POST /chats/{id}/messages {body?, attachment_id?, reply_to_id?}
- PATCH /chats/{id}/messages/{mid} {body}
- POST /chats/{id}/messages/{mid}/delete
- PUT  /chats/{id}/messages/{mid}/reaction {emoji|null}
- POST /chats/{id}/messages/{mid}/forward {chat_ids}
- POST /chats/{id}/read
- POST /chats/{id}/typing
- POST /attachments (multipart: file, voice=true|false) -> attachment
- GET  /files/{attachment_id}[?download=1]
- PUT  /blocks/{user_id} {blocked}

Limits: 60 messages per minute per person, 20 uploads per minute.
Chat messages are personal conversation, not changes made by staff, so no
audit_logs rows are written for them (the messages are their own record).

## DB-23 (migration 0028_chat.sql)
Tables (schema dcab, guards _guard_truncate and _guard_owner_only on all;
the app never deletes, removals are updates):
- chats (kind direct|group, title for groups 1..80, direct_key
  "<smaller uuid>:<larger uuid>" unique for direct chats, created_by,
  last_message_at)
- chat_participants (chat_id, user_id unique per chat, role admin|member,
  added_by, joined_at, left_at, last_read_at, delivered_at, cleared_at,
  pinned_at, archived_at, muted, typing_until)
- chat_attachments (uploaded_by, storage_key unique, content_type and kind
  image|video|audio|voice|document from fixed lists, file_name, size_bytes,
  sha256, width, height); rows never change
- chat_messages (chat_id, sender_user_id, kind text|attachment|system, body
  1..4000, attachment_id, reply_to_id, forwarded, edited_at, deleted_at;
  deleted -> no body, no attachment)
- chat_reactions (message_id, user_id unique per message, emoji 1..16 or
  NULL = removed)
- chat_blocks (blocker, blocked unique pair, not self, is_active)
- chat_presence (user_id unique, last_active_at)

Tests: DB t01 (app) direct key unique, group needs title, deleted message
keeps no body, reaction one per person, app cannot DELETE or TRUNCATE, all
FK columns indexed (00_common). API test_chat.py: find people (no email or
phone), direct chat created once, group admin rules, send / reply / edit
window / delete for everyone / reaction / forward, ticks move sent ->
delivered -> read, unread counts, delete chat hides old messages and a new
message brings it back, block stops direct messages, file upload types and
refusals, file access only for participants, a non-participant gets 404
everywhere. Regression: all DB folders and the full API suite.
