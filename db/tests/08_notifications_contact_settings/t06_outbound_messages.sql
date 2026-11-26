-- run_as: app
-- t06: outbound message CHECKs: email needs a subject and an email address, SMS a Bangladesh
--      mobile number; sent needs sent_at; failed needs last_error.
BEGIN;
DO $$
DECLARE ok boolean; s text;
  ins text := 'INSERT INTO dcab.outbound_messages (channel, to_address, subject, body, status, sent_at, last_error)'
              ' VALUES (%L, %L, %L, ''Body'', %L, %L, %L)';
BEGIN
  FOREACH s IN ARRAY ARRAY[
    format(ins, 'email', 'a@x.com', NULL, 'queued', NULL, NULL),
    format(ins, 'email', '01712345678', 'Hi', 'queued', NULL, NULL),
    format(ins, 'sms', 'a@x.com', NULL, 'queued', NULL, NULL),
    format(ins, 'sms', '01712345678', NULL, 'queued', NULL, NULL),
    format(ins, 'email', 'a@x.com', 'Hi', 'sent', NULL, NULL),
    format(ins, 'email', 'a@x.com', 'Hi', 'failed', NULL, NULL),
    format(ins, 'fax', 'a@x.com', 'Hi', 'queued', NULL, NULL)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't06_outbound_messages: accepted: %', s; END IF;
  END LOOP;

  EXECUTE format(ins, 'email', 'a@x.com', 'Hi', 'sent', now(), NULL);
  EXECUTE format(ins, 'sms', '+8801712345678', NULL, 'failed', NULL, 'Gateway timeout');
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t06_outbound_messages'; END $$;
