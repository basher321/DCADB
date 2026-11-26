-- run_as: app
-- t03: the admin application queue (submitted or under review, oldest first, LIMIT 50) runs
--      under 20 ms.
DO $$
DECLARE
  checks text[][] := ARRAY[
    ARRAY['admin queue', '20',
          'SELECT id, application_no, full_name, status, submitted_at FROM dcab.membership_applications'
          || ' WHERE status IN (''submitted'', ''under_review'') ORDER BY submitted_at LIMIT 50']];
  i int; k int; r record; t numeric; best numeric; report text := '';
BEGIN
  FOR i IN 1 .. array_length(checks, 1) LOOP
    best := NULL;
    FOR k IN 1 .. 3 LOOP
      FOR r IN EXECUTE 'EXPLAIN (ANALYZE, BUFFERS) ' || checks[i][3] LOOP
        IF r."QUERY PLAN" ~ '^Execution time: ' THEN
          t := substring(r."QUERY PLAN" FROM 'Execution time: ([0-9.]+) ms')::numeric;
        END IF;
      END LOOP;
      best := least(COALESCE(best, t), t);
    END LOOP;
    report := report || format(' | %s %s ms (limit %s ms)', checks[i][1], round(best, 2), checks[i][2]);
    IF best > checks[i][2]::numeric THEN
      RAISE EXCEPTION 't03_admin_queue: % took % ms, limit % ms', checks[i][1], round(best, 2), checks[i][2];
    END IF;
  END LOOP;
  RAISE NOTICE 'OK t03_admin_queue%', report;
END
$$;
