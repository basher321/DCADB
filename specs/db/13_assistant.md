# DB-13 Assistant answers and unanswered questions (for BE-10)

Why: specs/backend/10_reports_assistant.md reads and writes
assistant_answers and assistant_unanswered, but no earlier database step
created them, and BE-10 itself says "No database change". The owner chose
(2026-11-27) to add them in their own database step before BE-10. One
additive migration; nothing existing changes.

Scope: db/migrations/0017_assistant.sql, db/tests/13_assistant/t01_rules.sql.

Contract (schema dcab; CLAUDE.md conventions; guards on every new table)
1. assistant_answers (the answers staff edit in the admin portal)
   id uuid PK; topic text NOT NULL 2..60 characters, unique on lower(topic)
   (shown to visitors as a suggestion label); keywords text[] NOT NULL,
   1..30 items, each 2..40 characters and already lower-case (checked by
   the immutable function dcab.assistant_keywords_valid(text[]));
   answer text NULL 1..2000 characters; answer_source text NOT NULL DEFAULT
   'static' CHECK IN ('static', 'membership_fees', 'upcoming_events');
   a static answer needs answer text (the live sources build theirs from
   membership_categories and events); display_order integer NOT NULL
   DEFAULT 0, 0..10000; is_active boolean NOT NULL DEFAULT true;
   created_at, updated_at (trigger).
   Index (is_active, display_order).
   The app may SELECT, INSERT, UPDATE; no DELETE (deactivate instead).
2. assistant_unanswered (questions the assistant could not answer)
   id uuid PK; question text NOT NULL 1..500 characters; reviewed_at
   timestamptz NULL; reviewed_by uuid NULL FK users (the staff member who
   marked it reviewed), indexed; created_at, updated_at (trigger);
   CHECK reviewed_by IS NULL OR reviewed_at IS NOT NULL.
   No column for the asker: no user, IP, user agent or time zone.
   Indexes: (created_at DESC) WHERE reviewed_at IS NULL for the review
   list; (created_at DESC) for the full list.
   The app may SELECT, INSERT, UPDATE; no DELETE.
3. Guards: _guard_truncate and _guard_owner_only on both tables.
4. Starting answers (inserted by the migration, ASCII-escaped Bangla):
   Membership fees (membership_fees, order 10), Renewal (static, 20),
   Digital ID (static, 30), Events (upcoming_events, 40), Applications
   (static, 50), each with English and Bangla keywords (fees: ফি, চাঁদা,
   খরচ, টাকা; renewal: নবায়ন, মেয়াদ; ID: আইডি, কার্ড; events: ইভেন্ট,
   অনুষ্ঠান, সেমিনার; applications: আবেদন). Keywords are stored in Unicode
   NFC, the form the API compares in.

Tests: t01 (app) starting answers present and valid; keyword rules
(upper-case, 1-character and 31-item lists refused); static without
answer refused; unknown answer_source refused; duplicate topic in another
case refused; unanswered question length 1..500; reviewed_by without
reviewed_at refused; the app cannot DELETE from either table.
Regression: 00_common (FK indexes, guards) and all folders.
