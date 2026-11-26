-- run_as: app
-- t04: the statistics bar (members counted by status and category) runs under 50 ms.
DO $$
DECLARE
  checks text[][] := ARRAY[
    ARRAY['members by status and category', '50',
          'SELECT status, category_id, count(*) FROM dcab.members GROUP BY status, category_id']];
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
      RAISE EXCEPTION 't04_statistics: % took % ms, limit % ms', checks[i][1], round(best, 2), checks[i][2];
    END IF;
  END LOOP;
  RAISE NOTICE 'OK t04_statistics%', report;
END
$$;
