-- run_as: app
-- t03: setting keys must match the pattern and be unique; private settings are not public.
BEGIN;
DO $$
DECLARE ok boolean; n int;
BEGIN
  ok := false;
  BEGIN
    INSERT INTO dcab.site_settings (key, value) VALUES ('Bad Key', '1');
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't03_settings_rules: bad key accepted'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.site_settings (key, value) VALUES ('contact', '{}');
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't03_settings_rules: duplicate key accepted'; END IF;

  INSERT INTO dcab.site_settings (key, value, is_public) VALUES ('internal.test_flag', 'true', false);
  SELECT count(*) INTO n FROM dcab.site_settings_public_v WHERE key = 'internal.test_flag';
  IF n <> 0 THEN RAISE EXCEPTION 't03_settings_rules: private setting is public'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t03_settings_rules'; END $$;
