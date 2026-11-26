-- run_as: app
-- t07: contact message CHECKs reject a bad email, a bad phone, an unknown status and replied
--      without replied_at.
BEGIN;
DO $$
DECLARE ok boolean; s text; c uuid;
  ins text := 'INSERT INTO dcab.contact_messages (name, email, phone, subject, message, status)'
              ' VALUES (''Visitor Name'', %L, %L, ''Question'', ''Hello there'', %L)';
BEGIN
  FOREACH s IN ARRAY ARRAY[
    format(ins, 'not-an-email', NULL, 'new'),
    format(ins, 'v@x.com', '12345', 'new'),
    format(ins, 'v@x.com', NULL, 'archived'),
    format(ins, 'v@x.com', NULL, 'replied')] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't07_contact_messages: accepted: %', s; END IF;
  END LOOP;

  INSERT INTO dcab.contact_messages (name, email, phone, subject, message, ip)
  VALUES ('Visitor Name', 'v@x.com', '+8801812345678', 'Question', 'Hello there', '203.0.113.7') RETURNING id INTO c;
  UPDATE dcab.contact_messages SET status = 'replied', replied_at = now() WHERE id = c;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t07_contact_messages'; END $$;
