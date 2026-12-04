# BE-21 Chat: members and staff only

Why: the owner saw more people in the chat than members in the database
(2026-12-04). BE-17 let every active account chat: on live 50 people, of
whom 19 active members and 2 staff; the other 29 had only registered or
had an unfinished application. The owner chose: members and staff only.

Scope: api/app/services/chat_service.py, api/app/api/chat.py,
api/tests/test_chat.py, web/src/components/messenger.tsx. No database
change, no new package.

Contract
- May chat: an active account whose role is a staff role (content_editor,
  finance, admin, super_admin) or who has a member record with status
  active. Expired, suspended and terminated members, applicants and plain
  accounts may not.
- Every /v1/chat route: signed out 401 (unchanged); signed in but may not
  chat 403 {"error": {"code": "chat_members_only", ...}}.
- People search lists only people who may chat. Opening a direct chat,
  creating a group or adding people with someone who may not chat is
  422 validation_error ("Some of these people cannot be found.").
- Existing chats and messages are kept. A person who may no longer chat
  cannot open them; the others still see the old messages.
- Website Chats tab: on 403 it stops polling and shows "Chat is for DCAB
  members and staff. It opens once your membership is approved." with an
  Apply for membership button.

Tests: test_chat.py - members in these tests are active members; a plain
account is not listed and gets chat_members_only on people, chats and
unread; direct and group chats with it are 422; a member whose membership
expires gets 403.
