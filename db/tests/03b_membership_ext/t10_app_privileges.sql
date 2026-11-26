-- run_as: app
-- t10: dcenter_app cannot DELETE from or TRUNCATE the new tables, and cannot write through the views.
BEGIN;
DO $$
DECLARE
  z text := '''00000000-0000-4000-8000-000000000000''';
  s text; ok boolean;
BEGIN
  FOREACH s IN ARRAY ARRAY[
    'DELETE FROM dcab.number_sequences WHERE id = ' || z,
    'DELETE FROM dcab.membership_periods WHERE id = ' || z,
    'DELETE FROM dcab.membership_change_requests WHERE id = ' || z,
    'TRUNCATE dcab.number_sequences CASCADE',
    'TRUNCATE dcab.membership_periods CASCADE',
    'TRUNCATE dcab.membership_change_requests CASCADE'] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN insufficient_privilege THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't10_app_privileges: app was allowed: %', s; END IF;
  END LOOP;

  -- the views are read-only: any write fails (not updatable or not permitted)
  FOREACH s IN ARRAY ARRAY[
    'DELETE FROM dcab.member_directory_v WHERE id = ' || z,
    'DELETE FROM dcab.member_verification_v WHERE verify_code = ''x''',
    'INSERT INTO dcab.member_directory_v (full_name) VALUES (''x'')',
    'UPDATE dcab.member_directory_v SET city = ''x'' WHERE id = ' || z,
    'UPDATE dcab.member_verification_v SET full_name = ''x'' WHERE verify_code = ''x'''] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN insufficient_privilege OR object_not_in_prerequisite_state OR feature_not_supported THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't10_app_privileges: write through view allowed: %', s; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t10_app_privileges'; END $$;
