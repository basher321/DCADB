-- run_as: app
-- t01: DB-14 integration_settings accepts the LLM and signature keys, llm.api_key only as a secret,
--      and still refuses unknown keys.
BEGIN;
DO $$
DECLARE ok boolean;
BEGIN
  INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret) VALUES
    ('llm.enabled', 'gAAAAAt01', false), ('llm.model', 'gAAAAAt01', false), ('llm.api_key', 'gAAAAAt01', true),
    ('brand.signature_key', 'gAAAAAt01', false), ('brand.signatory_name', 'gAAAAAt01', false),
    ('brand.signatory_title', 'gAAAAAt01', false)
  ON CONFLICT (key) DO NOTHING;
  ok := false;
  BEGIN
    INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret) VALUES ('llm.unknown', 'gAAAAAt01', false);
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't01_keys: unknown key accepted'; END IF;
  ok := false;
  BEGIN
    UPDATE dcab.integration_settings SET is_secret = false WHERE key = 'llm.api_key';
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't01_keys: llm.api_key stored as not secret'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t01_keys'; END $$;
