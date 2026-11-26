-- run_as: app
-- t12: statistics count, division filter, periods by member, open request by member and
--      sequence by scope each use an index of their table (enable_seqscan off).
BEGIN;
SET LOCAL enable_seqscan = off;
DO $$
DECLARE
  z text := '''00000000-0000-4000-8000-000000000000''';
  checks text[][] := ARRAY[
    ARRAY['members count by status and category', 'members_status',
          'SELECT category_id, count(*) FROM dcab.members WHERE status = ''active'' GROUP BY category_id'],
    ARRAY['members by division', 'members_division_idx',
          'SELECT id FROM dcab.members WHERE division = ''dhaka'''],
    ARRAY['periods by member', 'membership_periods_',
          'SELECT * FROM dcab.membership_periods WHERE member_id = ' || z || ' ORDER BY period_start DESC'],
    ARRAY['open request by member', 'membership_change_requests_',
          'SELECT id FROM dcab.membership_change_requests WHERE member_id = ' || z || ' AND status = ''requested'''],
    ARRAY['sequence by scope', 'number_sequences_',
          'SELECT last_value FROM dcab.number_sequences WHERE scope = ''application:2026''']];
  i int; r record; plan text;
BEGIN
  FOR i IN 1 .. array_length(checks, 1) LOOP
    plan := '';
    FOR r IN EXECUTE 'EXPLAIN ' || checks[i][3] LOOP
      plan := plan || r."QUERY PLAN" || E'\n';
    END LOOP;
    IF plan !~ ('Index (Only )?Scan( Backward)? using ' || checks[i][2])
       AND plan !~ ('Bitmap Index Scan on ' || checks[i][2]) THEN
      RAISE EXCEPTION 't12_index_plans: % does not use an index: %', checks[i][1], plan;
    END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t12_index_plans'; END $$;
