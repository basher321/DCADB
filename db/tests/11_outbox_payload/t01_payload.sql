-- run_as: app
-- t01: outbound_messages.payload must be a JSON object; a body with a raw one-time link is
--      refused; the placeholder form with an encrypted link is accepted; is_mandatory defaults
--      to false.
BEGIN;
DO $$
DECLARE ok boolean; s text; m boolean;
BEGIN
  FOREACH s IN ARRAY ARRAY[
    'INSERT INTO dcab.outbound_messages (channel, to_address, subject, body, payload) VALUES (''email'', ''a@x.com'', ''Hi'', ''Body'', ''[]'')',
    'INSERT INTO dcab.outbound_messages (channel, to_address, subject, body) VALUES (''email'', ''a@x.com'', ''Hi'', ''Open https://dcaban.org/verify-email?token=AbCdEfGhIjKlMnOpQrStUvWxYz012345'')'] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't01_payload: accepted: %', s; END IF;
  END LOOP;

  INSERT INTO dcab.outbound_messages (channel, to_address, subject, body, payload, is_mandatory)
  VALUES ('email', 'a@x.com', 'Confirm', 'Open {link}', '{"link_enc": "gAAAAAB-encrypted"}', true);
  INSERT INTO dcab.outbound_messages (channel, to_address, subject, body)
  VALUES ('email', 'b@x.com', 'Notice', 'Plain notice') RETURNING is_mandatory INTO m;
  IF m IS DISTINCT FROM false THEN RAISE EXCEPTION 't01_payload: is_mandatory default is not false'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t01_payload'; END $$;
