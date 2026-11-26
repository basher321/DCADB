-- run_as: app
-- t10: no column in dcab looks like a stored plain secret (gateway passwords, API keys); only
--      *_hash columns, timestamps and true/false flags (such as integration_settings.is_secret)
--      may carry such words. Admin-entered credentials live only encrypted in
--      integration_settings.value_encrypted (DB-10).
DO $$
DECLARE bad text;
BEGIN
  SELECT string_agg(table_name || '.' || column_name, ', ') INTO bad
  FROM information_schema.columns
  WHERE table_schema IN ('dcab', 'dcab_meta')
    AND column_name ~ '(password|secret|api_key|apikey|store_pass|private_key)'
    AND column_name !~ '_hash$'
    AND data_type NOT IN ('boolean', 'timestamp with time zone');
  IF bad IS NOT NULL THEN RAISE EXCEPTION 't10_no_secrets: secret-like columns: %', bad; END IF;
  RAISE NOTICE 'OK t10_no_secrets';
END
$$;
