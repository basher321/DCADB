-- run_as: app
-- t14: the main events/training lookups each use an index of their table (enable_seqscan off).
BEGIN;
SET LOCAL enable_seqscan = off;
DO $$
DECLARE
  z text := '''00000000-0000-4000-8000-000000000000''';
  checks text[][] := ARRAY[
    ARRAY['upcoming published events', 'events_',
          'SELECT id FROM dcab.events WHERE status = ''published'' AND starts_at > now() ORDER BY starts_at LIMIT 20'],
    ARRAY['featured events', 'events_',
          'SELECT id FROM dcab.events WHERE status = ''published'' AND is_featured ORDER BY starts_at LIMIT 6'],
    ARRAY['registrations of one event by status', 'event_registrations_',
          'SELECT id FROM dcab.event_registrations WHERE event_id = ' || z || ' AND status = ''confirmed'''],
    ARRAY['a user''s event history', 'event_registrations_',
          'SELECT id FROM dcab.event_registrations WHERE user_id = ' || z],
    ARRAY['a user''s certificates', 'certificates_',
          'SELECT id FROM dcab.certificates WHERE user_id = ' || z || ' ORDER BY issued_on DESC'],
    ARRAY['certificate by verify_code', 'certificates_',
          'SELECT id FROM dcab.certificates WHERE verify_code = ''AAAAAAAAAAAAAAAA'''],
    ARRAY['CPD summary of one user', 'training_enrolments_',
          'SELECT * FROM dcab.training_enrolments WHERE user_id = ' || z || ' AND completed_at IS NOT NULL']];
  i int; r record; plan text;
BEGIN
  FOR i IN 1 .. array_length(checks, 1) LOOP
    plan := '';
    FOR r IN EXECUTE 'EXPLAIN ' || checks[i][3] LOOP plan := plan || r."QUERY PLAN" || E'\n'; END LOOP;
    IF plan !~ ('Index (Only )?Scan( Backward)? using ' || checks[i][2])
       AND plan !~ ('Bitmap Index Scan on ' || checks[i][2]) THEN
      RAISE EXCEPTION 't14_index_plans: % does not use an index: %', checks[i][1], plan;
    END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t14_index_plans'; END $$;
