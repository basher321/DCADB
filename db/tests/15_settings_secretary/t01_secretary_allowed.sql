-- run_as: app
-- t01 (BE-13, migration 0024): a site setting may name the secretary positions, but words like
--     secret, client_secret, password and api_key are still refused by site_settings_no_secret.
BEGIN;
DO $$
DECLARE v text;
BEGIN
  INSERT INTO dcab.site_settings (key, value, is_public)
  VALUES ('test.t01_secretary', '["general_secretary", "vice_president_general_secretary"]'::jsonb, true);

  FOREACH v IN ARRAY ARRAY['my secret', 'client_secret', 'SECRETS', 'password', 'api_key', 'private-key'] LOOP
    BEGIN
      INSERT INTO dcab.site_settings (key, value, is_public) VALUES ('test.t01_bad', to_jsonb(v), true);
      RAISE EXCEPTION 't01_secretary_allowed: value % was accepted', v;
    EXCEPTION WHEN check_violation THEN
      NULL;
    END;
  END LOOP;
  RAISE NOTICE 'OK t01_secretary_allowed';
END
$$;
ROLLBACK;
