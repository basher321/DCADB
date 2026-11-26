-- DB-09 sample data 09: refresh planner statistics for every table in schema dcab, so the
-- speed checks (db/tests/09_scale) see plans that match the loaded data. Staging only.

DO $$
DECLARE t text;
BEGIN
  FOR t IN SELECT c.relname FROM pg_class c
           WHERE c.relnamespace = 'dcab'::regnamespace AND c.relkind = 'r' ORDER BY 1 LOOP
    EXECUTE format('ANALYZE dcab.%I', t);
  END LOOP;
END
$$;
