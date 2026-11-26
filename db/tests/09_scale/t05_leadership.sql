-- run_as: app
-- t05: leadership_v lists exactly the active central committee's people (23 in the sample),
--      in serial order, and runs under 20 ms.
DO $$
DECLARE
  checks text[][] := ARRAY[ARRAY['leadership', '20', 'SELECT * FROM dcab.leadership_v']];
  i int; k int; r record; t numeric; best numeric; report text := ''; n bigint; bad bigint;
BEGIN
  SELECT count(*) INTO n FROM dcab.leadership_v;
  IF n <> (SELECT count(*) FROM dcab.committee_members p JOIN dcab.committees c ON c.id = p.committee_id
           WHERE c.kind = 'central' AND c.is_active AND p.status = 'active') OR n <> 23 THEN
    RAISE EXCEPTION 't05_leadership: leadership_v has % people', n;
  END IF;
  SELECT count(*) INTO bad FROM (
    SELECT position_rank, lag(position_rank) OVER () AS prev FROM (SELECT position_rank FROM dcab.leadership_v) s) x
  WHERE prev > position_rank;
  IF bad <> 0 THEN RAISE EXCEPTION 't05_leadership: positions out of serial order'; END IF;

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
      RAISE EXCEPTION 't05_leadership: % took % ms, limit % ms', checks[i][1], round(best, 2), checks[i][2];
    END IF;
  END LOOP;
  RAISE NOTICE 'OK t05_leadership%', report;
END
$$;
