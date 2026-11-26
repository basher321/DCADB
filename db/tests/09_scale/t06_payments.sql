-- run_as: app
-- t06: one member's payments (member_payments_v) and the last 30 days of finance_daily_v each
--      run under 50 ms.
DO $$
DECLARE
  uid uuid := (SELECT id FROM dcab.users WHERE email = 'sample.4321@example.test');
  checks text[][];
  i int; k int; r record; t numeric; best numeric; report text := '';
BEGIN
  IF uid IS NULL THEN RAISE EXCEPTION 't06_payments: sample user sample.4321 not found'; END IF;
  checks := ARRAY[
    ARRAY['member payments', '50',
          format('SELECT * FROM dcab.member_payments_v WHERE user_id = %L ORDER BY created_at DESC', uid)],
    ARRAY['finance last 30 days', '50',
          'SELECT * FROM dcab.finance_daily_v WHERE day >= (now() AT TIME ZONE ''Asia/Dhaka'')::date - 30 ORDER BY day']];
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
      RAISE EXCEPTION 't06_payments: % took % ms, limit % ms', checks[i][1], round(best, 2), checks[i][2];
    END IF;
  END LOOP;
  RAISE NOTICE 'OK t06_payments%', report;
END
$$;
