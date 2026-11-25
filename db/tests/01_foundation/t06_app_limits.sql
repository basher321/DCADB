-- run_as: app
-- t06: dcenter_app cannot create tables in dcab or write to the ledger.
BEGIN;
DO $$
DECLARE ok boolean;
BEGIN
  ok := false;
  BEGIN
    CREATE TABLE dcab.t06_probe (id int);
  EXCEPTION WHEN insufficient_privilege THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't06_app_limits: app could create a table in dcab'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab_meta.schema_migrations (filename, checksum) VALUES ('x.sql', repeat('a', 64));
  EXCEPTION WHEN insufficient_privilege THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't06_app_limits: app could write the ledger'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t06_app_limits'; END $$;
