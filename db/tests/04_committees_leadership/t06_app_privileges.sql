-- run_as: app
-- t06: dcenter_app cannot DELETE from or TRUNCATE committees and committee_members.
BEGIN;
DO $$
DECLARE
  z text := '''00000000-0000-4000-8000-000000000000''';
  s text; ok boolean;
BEGIN
  FOREACH s IN ARRAY ARRAY[
    'DELETE FROM dcab.committees WHERE id = ' || z,
    'DELETE FROM dcab.committee_members WHERE id = ' || z,
    'TRUNCATE dcab.committees CASCADE',
    'TRUNCATE dcab.committee_members CASCADE'] LOOP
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
