-- run_as: app
-- t07: the home page set - hero slides, Latest updates (4), upcoming published events (3) and
--      notices (5) - each runs under 20 ms.
DO $$
DECLARE
  checks text[][] := ARRAY[
    ARRAY['hero slides', '20', 'SELECT * FROM dcab.hero_slide_public_v'],
    ARRAY['latest updates', '20', 'SELECT * FROM dcab.latest_updates_v LIMIT 4'],
    ARRAY['upcoming events', '20',
          'SELECT * FROM dcab.event_public_v WHERE status = ''published'' AND starts_at > now() ORDER BY starts_at LIMIT 3'],
    ARRAY['notices', '20', 'SELECT * FROM dcab.post_public_v WHERE kind = ''notice'' LIMIT 5']];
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
      RAISE EXCEPTION 't07_home_page: % took % ms, limit % ms', checks[i][1], round(best, 2), checks[i][2];
    END IF;
  END LOOP;
  RAISE NOTICE 'OK t07_home_page%', report;
END
$$;
