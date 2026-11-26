-- run_as: app
-- t11: the main membership lookups each use an index of their table (enable_seqscan off).
BEGIN;
SET LOCAL enable_seqscan = off;
DO $$
DECLARE
  z text := '''00000000-0000-4000-8000-000000000000''';
  checks text[][] := ARRAY[
    ARRAY['open application by user', 'membership_applications_',
          'SELECT id FROM dcab.membership_applications WHERE applicant_user_id = ' || z
          || ' AND status IN (''draft'', ''submitted'', ''under_review'', ''changes_requested'')'],
    ARRAY['admin review queue', 'membership_applications_',
          'SELECT id FROM dcab.membership_applications WHERE status = ''submitted'' ORDER BY submitted_at LIMIT 50'],
    ARRAY['member by member_no', 'members_',
          'SELECT id FROM dcab.members WHERE member_no = ''DCAB-2026-0142'''],
    ARRAY['member by user', 'members_',
          'SELECT id FROM dcab.members WHERE user_id = ' || z],
    ARRAY['card by verify_code', 'member_id_cards_',
          'SELECT member_id, status FROM dcab.member_id_cards WHERE verify_code = ''abcdefghijklmnopqrstuv'''],
    ARRAY['directory prefix search', 'members_directory_name_idx',
          'SELECT display_name FROM dcab.members WHERE directory_visible AND status = ''active'''
          || ' AND lower(display_name) LIKE ''tah%'' ORDER BY lower(display_name) LIMIT 20']];
  i int; r record; plan text;
BEGIN
  FOR i IN 1 .. array_length(checks, 1) LOOP
    plan := '';
    FOR r IN EXECUTE 'EXPLAIN ' || checks[i][3] LOOP
      plan := plan || r."QUERY PLAN" || E'\n';
    END LOOP;
    IF plan !~ ('Index (Only )?Scan( Backward)? using ' || checks[i][2])
       AND plan !~ ('Bitmap Index Scan on ' || checks[i][2]) THEN
      RAISE EXCEPTION 't11_index_plans: % does not use an index: %', checks[i][1], plan;
    END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t11_index_plans'; END $$;
