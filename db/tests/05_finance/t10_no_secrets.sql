-- run_as: app
-- t10: no column in dcab looks like a stored secret (gateway passwords, API keys); only *_hash columns.
DO $$
DECLARE bad text;
BEGIN
  SELECT string_agg(table_name || '.' || column_name, ', ') INTO bad
  FROM information_schema.columns
  WHERE table_schema IN ('dcab', 'dcab_meta')
    AND column_name ~ '(password|secret|api_key|apikey|store_pass|private_key)'
    AND column_name !~ '_hash$'
    AND NOT (table_name = 'users' AND column_name = 'password_changed_at');
  IF bad IS NOT NULL THEN RAISE EXCEPTION 't10_no_secrets: secret-like columns: %', bad; END IF;
  RAISE NOTICE 'OK t10_no_secrets';
END
$$;
