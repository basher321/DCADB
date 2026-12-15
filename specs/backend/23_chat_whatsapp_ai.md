# BE-23 Chat: WhatsApp support for members, AI-written answers, Bangla/English

Why: the owner asked (2026-12-15) for the website chat to work like the
National Data Center's (ndc.bcc.gov.bd: an AI assistant with suggested
questions, Bangla and English, minimize, and WhatsApp support buttons that
open WhatsApp with a ready message), with a more powerful agent. The owner
chose (2026-12-15):
- WhatsApp numbers are entered later in Settings; the WhatsApp support
  buttons are for all members (active members and staff, the same people
  who may use Chats, BE-21);
- the AI writes answers, from DCAB's own data only;
- the AI switch (llm.enabled) is not changed by this work;
- no support tickets.
Nothing else in the software is added or removed.

Scope: db/migrations/0033_whatsapp_numbers.sql; db/tests/20_whatsapp/;
api/app/settings_admin.py (setting whatsapp.numbers, its check);
api/app/services/llm_service.py (answer_from_facts), agent_service.py
(facts), assistant_service.py (AI answer, language);
api/app/api/assistant.py (GET /v1/assistant/whatsapp);
api/app/schemas/assistant.py (lang, WhatsApp bodies);
api/tests/test_chat_whatsapp_ai.py (new), api/tests/test_agent.py (the
failover test checks only the two routing calls, since the answer step adds
calls; a JSON-looking reply is still never shown);
web/src/components/chat.tsx, web/src/app/globals.css (chat styles),
web/src/app/admin/settings/settings-form.tsx (WhatsApp card, AI help text).
No new package.

## 1. WhatsApp numbers (setting)
- New integration setting `whatsapp.numbers` (group whatsapp, not secret,
  super admin, encrypted like the others). Value: 1 to 6 lines
  "Label: number", label 1-40 characters without ":", number a Bangladesh
  mobile (01XXXXXXXXX, 8801XXXXXXXXX or +8801XXXXXXXXX, spaces and dashes
  ignored). Stored normalised as "Label: 8801XXXXXXXXX" lines; anything else
  is 422. Empty clears it.
- Migration 0033 adds the key to integration_settings_key_valid (not secret).
- Settings > AI assistant shows a "WhatsApp support" card with this field.

## 2. GET /v1/assistant/whatsapp?lang=en|bn
- Signed out, or signed in but not allowed in Chats (chat_service.may_chat):
  200 {"numbers": [], "text": ""} (the website shows no WhatsApp button).
- A member or staff: {"numbers": [{"label", "number", "link"}], "text"} where
  link = https://wa.me/<number>?text=<text, URL-encoded> and text is the
  ready message: "Hello DCAB, I am <name> (member <member no>). I need help
  with: " (staff: "(DCAB staff)"); Bangla when lang=bn. Not rate limited, no
  audit (read only).

## 3. AI-written answers (POST /v1/assistant/ask)
- Body gains optional lang "en" | "bn" (default: the language of the
  question). Everything before the AI step is unchanged: staff answers,
  built-in topics, follow-ups, and the classifier (an AI provider picks a
  topic, whose answer is built from database rows with cards).
- New: when the classifier answers "other", the providers (same failover,
  same order, only when llm.enabled and a key exist) are asked to answer
  from DCAB facts: the plain-text answers of the about, leadership,
  committees, fees, apply, events, training, publications, partners,
  organizations, news, contact and directory-count builders, plus member
  benefits (each type's benefits and the home page's member benefits setting)
  (database rows, at most 12000 characters). Rules in the prompt: use only these facts; at
  most 150 words; reply in Bangla when lang=bn, English when lang=en, else
  the question's language; plain text; if the facts do not answer, reply
  exactly NO_ANSWER. The reply is shown as a text block titled "AI" plus a
  link to the Contact page; topic "AI answer".
- NO_ANSWER, an empty reply, a reply that looks like JSON, or every provider
  failing -> the fallback as before (FALLBACK, assistant_unanswered row). With
  lang=bn the fallback text is Bangla.
- Only the question and DCAB's public facts are sent to the provider; nothing
  about the person asking. The question and reply are not logged.
- When every classifier call fails (no usable reply), the result is the
  fallback, as before.
- Added after the first live check (2026-12-15: the AI routed almost every
  question to a topic, so it rarely wrote an answer): when the topic itself
  came from the AI (not from keywords), the providers also write the answer to
  the question from the facts, that topic's answer first. Shown as the "AI"
  text block followed by the topic's cards and buttons; topic = the topic's
  label. NO_ANSWER or failure -> the topic's database answer exactly as before.
  Keyword-matched questions never reach the AI.

## 4. Website chat (chat.tsx)
- Header: a language switch EN / বাংলা (kept in localStorage), a minimize
  button (hides the panel, keeps the conversation) and the close button (hides
  the panel and starts a new AI conversation; while an application is in
  progress it only hides, as today).
- The greeting shows suggested questions (fees, how to apply, events,
  leadership, contact) in the chosen language; the greeting, placeholder,
  Send and the fallback text follow the language; lang is sent with every
  question.
- Members and staff: a "WhatsApp support" button under the messages opens a
  list of the numbers (label); each opens WhatsApp with the ready message in
  a new tab. The fallback answer also offers it. Others never see it.
  On a computer the button opens https://web.whatsapp.com/send?phone=..&text=..
  directly (owner 2026-12-15: through wa.me, WhatsApp Web showed the ready text
  twice); phones use the wa.me link from the API.
  Each button shows its label and the number (owner 2026-12-15: "I can't find any
  WhatsApp number"), e.g. "Founder & President · +880 1767-279479".

Tests: db 20_whatsapp/t01 (key accepted as not secret, refused as secret);
api: the setting check (good lines normalised, bad lines 422, 7 lines 422);
whatsapp endpoint (signed out, plain account and expired member get no
numbers; active member and staff get numbers, link and their name/member no;
Bangla text); AI answer shown with title AI on "other"; NO_ANSWER, JSON-like
and failing providers fall back and store the question; lang=bn fallback
text is Bangla; classifier prose still never shown. Regression: all folders.
