-- run_as: app
-- t01 (DB-22, migration 0027): the new LLM provider keys are accepted; the three API keys must be
--     stored as secret and the order and model keys as not secret; an unknown key is refused.
BEGIN;
DO $$
DECLARE k text; ok boolean;
BEGIN
  FOREACH k IN ARRAY ARRAY['llm.openai_api_key', 'llm.groq_api_key', 'llm.gemini_api_key'] LOOP
    INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret) VALUES (k, 'gAAAAAtest', true);
  END LOOP;
  FOREACH k IN ARRAY ARRAY['llm.order', 'llm.openai_model', 'llm.groq_model', 'llm.gemini_model'] LOOP
    INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret) VALUES (k, 'gAAAAAtest', false);
  END LOOP;

  FOREACH k IN ARRAY ARRAY[
    'INSERT INTO dcab.integration_settings (key, value_encrypted, is_secret) VALUES (''llm.mistral_api_key'', ''gAAAAAx'', true)',
    'UPDATE dcab.integration_settings SET is_secret = false WHERE key = ''llm.groq_api_key''',
    'UPDATE dcab.integration_settings SET is_secret = true WHERE key = ''llm.order'''] LOOP
    ok := false;
    BEGIN
      EXECUTE k;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't01_provider_keys: accepted: %', k; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t01_provider_keys'; END $$;
