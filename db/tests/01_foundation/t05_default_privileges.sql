-- run_as: migrator
-- t05: a new table in dcab gives dcenter_app SELECT, INSERT, UPDATE but not DELETE or TRUNCATE.
BEGIN;
CREATE TABLE dcab.t05_probe (id uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid());
DO $$
BEGIN
  IF NOT has_table_privilege('dcenter_app', 'dcab.t05_probe', 'SELECT')
     OR NOT has_table_privilege('dcenter_app', 'dcab.t05_probe', 'INSERT')
     OR NOT has_table_privilege('dcenter_app', 'dcab.t05_probe', 'UPDATE') THEN
    RAISE EXCEPTION 't05_default_privileges: app is missing SELECT/INSERT/UPDATE';
  END IF;
  IF has_table_privilege('dcenter_app', 'dcab.t05_probe', 'DELETE') THEN
    RAISE EXCEPTION 't05_default_privileges: app has DELETE';
  END IF;
  IF has_table_privilege('dcenter_app', 'dcab.t05_probe', 'TRUNCATE') THEN
    RAISE EXCEPTION 't05_default_privileges: app has TRUNCATE';
  END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t05_default_privileges'; END $$;
