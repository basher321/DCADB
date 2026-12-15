-- run_as: app
-- t01 (DB-24, migration 0033): whatsapp.numbers is an accepted integration setting key, stored as not
--     secret; storing it as secret is refused.
BEGIN;
DO $$
DECLARE ok boolean := false;
BEGIN
  INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret) VALUES ('whatsapp.numbers', 'gAAAAAtest', false);
  BEGIN
    UPDATE dcab.integration_settings SET is_secret = true WHERE key = 'whatsapp.numbers';
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't01_whatsapp_key: whatsapp.numbers accepted as secret'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t01_whatsapp_key'; END $$;
