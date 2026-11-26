-- run_as: app
-- t08: a member's newest 20 notifications, their unread count, and the public QR check by
--      verify_code each run under 10 ms.
DO $$
DECLARE
  uid uuid := (SELECT id FROM dcab.users WHERE email = 'sample.4321@example.test');
  checks text[][];
  i int; k int; r record; t numeric; best numeric; report text := '';
BEGIN
  IF uid IS NULL THEN RAISE EXCEPTION 't08_member_lookups: sample user sample.4321 not found'; END IF;
  checks := ARRAY[
    ARRAY['newest notifications', '10',
          format('SELECT * FROM dcab.notifications WHERE user_id = %L ORDER BY created_at DESC LIMIT 20', uid)],
    ARRAY['unread count', '10',
          format('SELECT count(*) FROM dcab.notifications WHERE user_id = %L AND read_at IS NULL', uid)],
    ARRAY['QR check', '10',
          'SELECT * FROM dcab.member_verification_v WHERE verify_code = ''SAMPLE0000000000004321''']];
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
      RAISE EXCEPTION 't08_member_lookups: % took % ms, limit % ms', checks[i][1], round(best, 2), checks[i][2];
    END IF;
  END LOOP;
  RAISE NOTICE 'OK t08_member_lookups%', report;
END
$$;
