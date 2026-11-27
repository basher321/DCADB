-- DB-13 Assistant answers and unanswered questions (specs/db/13_assistant.md), for BE-10.
-- Additive; applied by db/migrate.sh as dcenter_migrator inside one transaction.

-- Keywords: 1..30 items, each 2..40 characters and already lower-case.
CREATE FUNCTION dcab.assistant_keywords_valid(k text[]) RETURNS boolean
LANGUAGE sql IMMUTABLE AS $$
  SELECT cardinality(k) BETWEEN 1 AND 30
     AND NOT EXISTS (SELECT 1 FROM unnest(k) AS w
                     WHERE w IS NULL OR char_length(w) NOT BETWEEN 2 AND 40 OR w <> lower(w))
$$;

-- 1. assistant_answers -------------------------------------------------------------------------
CREATE TABLE dcab.assistant_answers (
  id             uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  topic          text NOT NULL CONSTRAINT assistant_answers_topic_length CHECK (char_length(topic) BETWEEN 2 AND 60),
  keywords       text[] NOT NULL CONSTRAINT assistant_answers_keywords_valid CHECK (dcab.assistant_keywords_valid(keywords)),
  answer         text NULL CONSTRAINT assistant_answers_answer_length CHECK (char_length(answer) BETWEEN 1 AND 2000),
  answer_source  text NOT NULL DEFAULT 'static' CONSTRAINT assistant_answers_source_valid CHECK (answer_source IN (
                   'static', 'membership_fees', 'upcoming_events')),
  display_order  integer NOT NULL DEFAULT 0 CONSTRAINT assistant_answers_order_range CHECK (display_order BETWEEN 0 AND 10000),
  is_active      boolean NOT NULL DEFAULT true,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT assistant_answers_static_has_answer CHECK (answer_source <> 'static' OR answer IS NOT NULL)
);
CREATE UNIQUE INDEX assistant_answers_topic_key ON dcab.assistant_answers (lower(topic));
CREATE INDEX assistant_answers_active_order_idx ON dcab.assistant_answers (is_active, display_order);
CREATE TRIGGER assistant_answers_set_updated_at BEFORE UPDATE ON dcab.assistant_answers
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 2. assistant_unanswered (only the question; nothing about the person who asked) -----------------
CREATE TABLE dcab.assistant_unanswered (
  id           uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  question     text NOT NULL CONSTRAINT assistant_unanswered_question_length CHECK (char_length(question) BETWEEN 1 AND 500),
  reviewed_at  timestamptz NULL,
  reviewed_by  uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT assistant_unanswered_reviewed_consistent CHECK (reviewed_by IS NULL OR reviewed_at IS NOT NULL)
);
CREATE INDEX assistant_unanswered_reviewed_by_idx ON dcab.assistant_unanswered (reviewed_by);
CREATE INDEX assistant_unanswered_open_idx ON dcab.assistant_unanswered (created_at DESC) WHERE reviewed_at IS NULL;
CREATE INDEX assistant_unanswered_created_idx ON dcab.assistant_unanswered (created_at DESC);
CREATE TRIGGER assistant_unanswered_set_updated_at BEFORE UPDATE ON dcab.assistant_unanswered
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 3. Guards (CLAUDE.md, specs/db/03c_owner_guards.md): no TRUNCATE, no DELETE for the app ---------
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['assistant_answers', 'assistant_unanswered'] LOOP
    EXECUTE format('CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
    EXECUTE format('CREATE TRIGGER _guard_owner_only BEFORE DELETE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
  END LOOP;
END
$$;

-- 4. Starting answers (Bangla keywords as Unicode escapes in NFC; the file stays ASCII) ------------
INSERT INTO dcab.assistant_answers (topic, keywords, answer, answer_source, display_order) VALUES
  ('Membership fees',
   ARRAY['fee', 'fees', 'cost', 'costs', 'price', 'charge', 'subscription', 'payment', U&'\09AB\09BF', U&'\099A\09BE\0981\09A6\09BE', U&'\0996\09B0\099A', U&'\099F\09BE\0995\09BE']::text[],
   NULL, 'membership_fees', 10),
  ('Renewal',
   ARRAY['renew', 'renewal', 'expire', 'expiry', 'expired', 'extend', U&'\09A8\09AC\09BE\09AF\09BC\09A8', U&'\09AE\09C7\09AF\09BC\09BE\09A6']::text[],
   'You can renew from your member portal (Renew membership). We remind you by email 30 days and 7 days before your membership ends, and life members never need to renew.', 'static', 20),
  ('Digital ID',
   ARRAY['id', 'card', 'digital', 'qr', 'verify', U&'\0986\0987\09A1\09BF', U&'\0995\09BE\09B0\09CD\09A1']::text[],
   'Your digital member ID card is in your member portal. It has a QR code that anyone can scan to check that your membership is valid.', 'static', 30),
  ('Events',
   ARRAY['event', 'events', 'seminar', 'conference', 'meeting', 'agm', 'workshop', 'webinar', U&'\0987\09AD\09C7\09A8\09CD\099F', U&'\0985\09A8\09C1\09B7\09CD\09A0\09BE\09A8', U&'\09B8\09C7\09AE\09BF\09A8\09BE\09B0']::text[],
   NULL, 'upcoming_events', 40),
  ('Applications',
   ARRAY['apply', 'application', 'applications', 'join', 'register', 'signup', 'status', 'approval', U&'\0986\09AC\09C7\09A6\09A8']::text[],
   'Apply online from the Membership page: choose a category, fill in your details, upload the documents it asks for and pay the application fee. Staff review each application and you get an email at each step.', 'static', 50);
