-- run_as: app
-- t09: dcenter_app cannot DELETE from or TRUNCATE the membership tables (documents: DELETE only).
BEGIN;
DO $$
DECLARE
  z text := '''00000000-0000-4000-8000-000000000000''';
  stmts text[] := ARRAY[
    'DELETE FROM dcab.membership_categories WHERE id = ' || z,
    'DELETE FROM dcab.membership_applications WHERE id = ' || z,
    'DELETE FROM dcab.members WHERE id = ' || z,
    'DELETE FROM dcab.member_id_cards WHERE id = ' || z,
    'DELETE FROM dcab.member_number_counters WHERE id = ' || z,
    'TRUNCATE dcab.membership_categories',
    'TRUNCATE dcab.membership_applications',
    'TRUNCATE dcab.application_documents',
    'TRUNCATE dcab.members',
    'TRUNCATE dcab.member_id_cards',
    'TRUNCATE dcab.member_number_counters'];
  s text; ok boolean;
BEGIN
  FOREACH s IN ARRAY stmts LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN insufficient_privilege THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't09_app_privileges: app was allowed: %', s; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t09_app_privileges'; END $$;
