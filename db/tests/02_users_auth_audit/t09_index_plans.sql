-- run_as: app
-- t09: login by email, session by token_hash and the audit screen query each use an index of their table.
BEGIN;
SET LOCAL enable_seqscan = off;
DO $$
DECLARE
  checks text[][] := ARRAY[
    ARRAY['login by email', 'users_',
          'SELECT id, password_hash FROM dcab.users WHERE lower(email) = lower(''Tahmina@X.com'')'],
    ARRAY['session by token_hash', 'user_sessions_',
          'SELECT user_id FROM dcab.user_sessions WHERE token_hash = ' || quote_literal(repeat('a', 64))],
    ARRAY['audit newest 50 for one entity', 'audit_logs_',
          'SELECT * FROM dcab.audit_logs WHERE entity_type = ''member'' AND entity_id = ''00000000-0000-4000-8000-000000000000'' ORDER BY occurred_at DESC LIMIT 50']];
  i int; r record; plan text;
BEGIN
  FOR i IN 1 .. array_length(checks, 1) LOOP
    plan := '';
    FOR r IN EXECUTE 'EXPLAIN ' || checks[i][3] LOOP
      plan := plan || r."QUERY PLAN" || E'\n';
    END LOOP;
    IF plan !~ ('Index (Only )?Scan( Backward)? using ' || checks[i][2])
       AND plan !~ ('Bitmap Index Scan on ' || checks[i][2]) THEN
      RAISE EXCEPTION 't09_index_plans: % does not use an index: %', checks[i][1], plan;
    END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t09_index_plans'; END $$;
