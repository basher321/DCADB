-- run_as: app
-- t11: dcenter_app cannot DELETE from or TRUNCATE the finance tables.
BEGIN;
DO $$
DECLARE
  z text := '''00000000-0000-4000-8000-000000000000''';
  s text; ok boolean;
BEGIN
  FOREACH s IN ARRAY ARRAY[
    'DELETE FROM dcab.invoices WHERE id = ' || z,
    'DELETE FROM dcab.payments WHERE id = ' || z,
    'DELETE FROM dcab.refunds WHERE id = ' || z,
    'DELETE FROM dcab.gateway_events WHERE id = ' || z,
    'TRUNCATE dcab.invoices CASCADE',
    'TRUNCATE dcab.payments CASCADE',
    'TRUNCATE dcab.refunds CASCADE',
    'TRUNCATE dcab.gateway_events CASCADE'] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN insufficient_privilege THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't11_app_privileges: app was allowed: %', s; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t11_app_privileges'; END $$;
