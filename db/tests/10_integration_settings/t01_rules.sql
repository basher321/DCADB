-- run_as: app
-- t01: integration_settings accepts only known keys and encrypted (Fernet) values, marks exactly
--      the two password keys as secret, keeps one row per key, and the app cannot delete rows.
BEGIN;
DO $$
DECLARE
  enc text := 'gAAAAABpZXhhbXBsZS1lbmNyeXB0ZWQtdmFsdWU=';
  ok boolean; s text;
BEGIN
  FOREACH s IN ARRAY ARRAY[
    format('INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret) VALUES (''mail.unknown'', %L, false)', enc),
    'INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret) VALUES (''mail.smtp_host'', ''mail.example.com'', false)',
    format('INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret) VALUES (''mail.smtp_password'', %L, false)', enc),
    format('INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret) VALUES (''mail.smtp_host'', %L, true)', enc)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't01_rules: accepted: %', s; END IF;
  END LOOP;

  INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret) VALUES ('sslcommerz.store_password', enc, true);
  ok := false;
  BEGIN
    INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret) VALUES ('sslcommerz.store_password', enc, true);
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't01_rules: duplicate key accepted'; END IF;

  ok := false;
  BEGIN
    DELETE FROM dcab.integration_settings WHERE key = 'sslcommerz.store_password';
  EXCEPTION WHEN insufficient_privilege THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't01_rules: app deleted a setting'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t01_rules'; END $$;
