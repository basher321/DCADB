-- run_as: app
-- t08: committee by slug and the active people of one committee use an index (enable_seqscan off).
BEGIN;
SET LOCAL enable_seqscan = off;
DO $$
DECLARE
  checks text[][] := ARRAY[
    ARRAY['committee by slug', 'committees_',
          'SELECT id FROM dcab.committees WHERE slug = ''central-committee'''],
    ARRAY['active people of one committee', 'committee_members_',
          'SELECT full_name FROM dcab.committee_members WHERE committee_id = ''00000000-0000-4000-8000-000000000000'''
          || ' AND status = ''active'' ORDER BY position_order']];
  i int; r record; plan text;
BEGIN
  FOR i IN 1 .. array_length(checks, 1) LOOP
    plan := '';
    FOR r IN EXECUTE 'EXPLAIN ' || checks[i][3] LOOP plan := plan || r."QUERY PLAN" || E'\n'; END LOOP;
    IF plan !~ ('Index (Only )?Scan( Backward)? using ' || checks[i][2])
       AND plan !~ ('Bitmap Index Scan on ' || checks[i][2]) THEN
      RAISE EXCEPTION 't08_index_plans: % does not use an index: %', checks[i][1], plan;
    END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t08_index_plans'; END $$;
