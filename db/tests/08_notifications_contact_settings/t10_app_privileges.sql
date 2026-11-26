-- run_as: app
-- t10: dcenter_app gets insufficient_privilege on DELETE and TRUNCATE of the five DB-08 tables.
BEGIN;
DO $$
DECLARE t text; s text; ok boolean;
BEGIN
  FOREACH t IN ARRAY ARRAY['site_settings', 'receipts', 'notifications', 'outbound_messages', 'contact_messages'] LOOP
    FOREACH s IN ARRAY ARRAY[
      format('DELETE FROM dcab.%I WHERE id = ''00000000-0000-4000-8000-000000000000''', t),
      format('TRUNCATE dcab.%I CASCADE', t)] LOOP
      ok := false;
      BEGIN
        EXECUTE s;
      EXCEPTION WHEN insufficient_privilege THEN ok := true;
      END;
      IF NOT ok THEN RAISE EXCEPTION 't10_app_privileges: app was allowed: %', s; END IF;
    END LOOP;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t10_app_privileges'; END $$;
