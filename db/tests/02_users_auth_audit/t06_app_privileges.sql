-- run_as: app
-- t06: dcenter_app gets insufficient_privilege on DELETE/TRUNCATE users and DELETE/UPDATE audit_logs.
BEGIN;
DO $$
DECLARE stmts text[] := ARRAY[
    'DELETE FROM dcab.users WHERE id = ''00000000-0000-4000-8000-000000000000''',
    'TRUNCATE dcab.users CASCADE',
    'DELETE FROM dcab.audit_logs WHERE id = ''00000000-0000-4000-8000-000000000000''',
    'UPDATE dcab.audit_logs SET summary = ''x'' WHERE id = ''00000000-0000-4000-8000-000000000000'''];
  s text; ok boolean;
BEGIN
  FOREACH s IN ARRAY stmts LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN insufficient_privilege THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't06_app_privileges: app was allowed: %', s; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t06_app_privileges'; END $$;
