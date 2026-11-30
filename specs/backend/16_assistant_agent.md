# BE-16 Assistant agent: database-only answers, apply in the chat, LLM failover

Why: the owner asked (2026-11-30) for an agent in the website chat that
1. takes the applicant's information and documents, fills and submits the
   membership application, handles payment when the type needs it (none when
   free), and the applicant gets an email when an admin approves;
2. answers only from the database, only about: leadership, committees,
   membership types and fees, member directory, how to apply, events,
   training, publications and partners;
3. uses Claude, GPT, Groq and others with failover (one fails, the next
   takes over);
4. has a smarter chat UI (generative UI: answers render as cards and
   buttons);
5. keeps the API key settings on the Settings page.

Scope: db/migrations/0027_llm_providers.sql; db/tests/17_llm_providers/;
api/app/services/agent_service.py (new), assistant_service.py,
llm_service.py; api/app/api/assistant.py; api/app/schemas/assistant.py;
api/app/settings_admin.py; api/tests/test_agent.py (new), test_assistant.py,
test_super_admin_settings.py where they meet the change;
web/src/components/chat.tsx; web/src/app/globals.css (chat styles);
web/src/app/admin/settings/settings-form.tsx (AI assistant tab text and test).
No new package (OpenAI, Groq and Gemini are called over HTTPS with httpx,
already pinned).

Contract
1. Answers are database data only. POST /v1/assistant/ask {question}
   (unchanged path, 20 per minute per IP) returns
   {answer, topic, suggestions, blocks}. `answer` is plain text built from
   database rows; `blocks` (new) are UI blocks built from the same rows:
   text, cards (title, subtitle, body, image, href, badge, action) and
   actions (label, kind link|ask|apply, value). The model never writes text
   the visitor sees.
2. Topics (built-in, English and Bangla keywords, prefix match as before):
   leadership (committee_service.leadership), committees
   (public_committees), types and fees (active membership categories with
   the payment switch, documents and benefits), member directory (counts by
   type; with a search word, up to 5 public directory rows), how to apply
   (steps, documents per type, fees, plus "Apply here in the chat"), events
   (upcoming, published), training (upcoming courses), publications, partners.
   The staff answers in assistant_answers keep working (their text is also
   database data); fees and events answers now carry cards.
3. No keyword match: when llm.enabled is true and at least one provider has
   a key, the providers are asked in llm.order (default claude, openai,
   groq, gemini) to classify the question into one topic (or "other") and
   an optional directory search word, as JSON. A failure, timeout, bad JSON
   or unknown topic moves to the next provider. A topic -> that topic's
   database answer; "other" or all failed -> the fixed fallback listing what
   the assistant can help with, and the question is stored in
   assistant_unanswered (as before). Only the question text is sent.
4. Providers: claude (Anthropic SDK, llm.api_key, llm.model), openai
   (llm.openai_api_key, llm.openai_model, default gpt-5-mini), groq
   (llm.groq_api_key, llm.groq_model, default llama-3.3-70b-versatile),
   gemini (llm.gemini_api_key, llm.gemini_model, default gemini-2.5-flash).
   Keys are stored encrypted (integration_settings, secret, never returned or
   logged). POST /v1/admin/settings/llm/test asks every provider that has a
   key and returns per-provider ok/error (+ model and answer of the first
   that worked, as before).
5. Apply in the chat (web): the apply block runs the existing applicant API
   (/v1/applications...) with the visitor's session: sign in or create an
   account first; choose a type (cards with fee or "Free registration");
   details; upload each required document; eligibility checklist; submit.
   Paid type: the invoice's Pay now button (SSLCommerz); the gateway's
   confirmation marks it paid and moves the application to review
   automatically (existing). The agent never marks a payment paid itself.
   Free type: straight to review. On approval the existing
   application.approved email is sent.
6. Settings page, AI assistant tab: all provider keys and models, the order,
   the on/off switch, and a test button showing each provider's result.

DB-22 (migration 0027): integration_settings keys add llm.order,
llm.openai_api_key, llm.openai_model, llm.groq_api_key, llm.groq_model,
llm.gemini_api_key, llm.gemini_model; the three new *_api_key are secret.

Tests: DB t01 (app) new keys accepted, secret rule enforced. API: each topic
answers from database rows (changing a row changes the answer); out of
scope -> fallback + unanswered row; failover: first provider fails, second
classifies -> database answer; provider prose is never shown; all fail ->
fallback; settings keys encrypted and never returned; test endpoint lists
each provider. Regression: all folders and the full API suite.
