-- run_as: app
-- t02: directory search by part of a name or profession (LIMIT 50) runs under 50 ms.
DO $$
DECLARE
  checks text[][] := ARRAY[
    ARRAY['directory search', '50',
          'SELECT * FROM dcab.member_directory_v WHERE full_name ILIKE ''%rahman%'' OR profession ILIKE ''%engineer%'''
          || ' ORDER BY full_name LIMIT 50']];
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
      RAISE EXCEPTION 't02_directory_search: % took % ms, limit % ms', checks[i][1], round(best, 2), checks[i][2];
    END IF;
  END LOOP;
  RAISE NOTICE 'OK t02_directory_search%', report;
END
$$;
