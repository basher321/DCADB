# BE-19 Assistant agent: website information, and commands for super admins

Why: the owner asked (2026-12-02) that the chat agent
1. answers from the database and from this website's information; when a
   question is outside both, it gives the short message that exists now
   (assistant_service.FALLBACK, unchanged);
2. fills the membership form and sends it for admin approval (exists since
   BE-16: the "Apply here in the chat" wizard; unchanged);
3. carries out a super admin's commands on the super admin's behalf.
Nothing else in the software is added or removed.

Scope: api/app/services/agent_service.py (four website topics),
api/app/services/command_service.py (new), api/app/api/assistant.py,
api/app/schemas/assistant.py (two block types, confirm body),
api/tests/test_agent_commands.py (new); web/src/components/chat.tsx,
web/src/app/globals.css. No migration, no new package.

## 1. Website information (agent_service topics, database rows as before)
- about: published CMS pages (page_public_v): title, summary or the start of
  the page text; link /about for the about page.
- news: latest published news, notices and announcements (post_public_v),
  pinned first, up to 6 cards linking /news/<slug> (link_url when set).
- organizations: CAB and BITPFC (partner_organization_public_v): name and
  the start of the page text, links /cab and /bitpfc.
- contact: public contact settings (email, phone, address, office hours) and
  social links (site_settings_public_v); link /contact.
Keywords in English and Bangla as the other topics; the AI classifier sees
the new topics too. Out of scope -> FALLBACK and an assistant_unanswered
row, exactly as now.

## 2. Super admin commands
Who: a signed-in super admin (session checked on every call), and only when
the AI assistant is on (llm.enabled) with at least one provider key. Anyone
else, or a super admin whose message is a normal question, gets the normal
assistant answer.

How (POST /v1/assistant/ask, same path):
1. The message goes to the AI providers (failover as BE-16) with the list of
   operations: every /v1/admin route of this API (method, path, query and
   body fields, purpose), except file uploads and file downloads. The model
   replies with JSON: call one operation, done (short answer), or
   not_command (-> normal assistant answer).
2. Look-ups (GET) run at once as the super admin; their results go back to
   the model for the next step (at most 6 steps per message).
3. A change (POST, PUT, PATCH) is never run straight away. The chat shows a
   confirm card: what the step does, the exact method, path and body. Only
   the super admin's Confirm runs it (POST /v1/assistant/command/confirm
   {token}); Cancel drops it. The token is encrypted (Fernet,
   OUTBOX_LINK_KEY), bound to that super admin, valid 15 minutes and used
   once per process. After a confirmed change the agent continues (e.g. the
   next change of "approve all three"), each change confirmed separately.
4. Every operation runs through the API itself with the super admin's own
   session, so all existing rules, validation, permissions and audit rows
   apply unchanged; the audit log shows the super admin as the actor.
5. The model's short texts are shown labelled as the agent's; results of
   look-ups are shown as collapsible data. Errors from the API are shown as
   they come.
6. Limits: 10 commands and 20 confirms per minute per super admin. The
   command text and results are never logged (only method and path).
   Look-up results are sent to the enabled AI provider(s) to plan the next
   step; secret settings are never returned by the API.

Blocks: confirm {title, text "METHOD path", code (JSON body), token};
data {title, code (JSON)}.

Tests (API, providers faked): each website topic answers from rows
(changing a row changes the answer); out of scope -> FALLBACK; a member,
an admin and a signed-out visitor never reach the command agent; a super
admin's question the model marks not_command gets the normal answer; a
GET step runs and its result reaches the model; a change returns a confirm
card and changes nothing until confirm; confirm runs it as the super admin
(audit actor), a token of another user, a changed or expired token is
refused; uploads and non-admin paths are refused. Regression: full suite.
