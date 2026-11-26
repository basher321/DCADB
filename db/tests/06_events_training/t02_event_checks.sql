-- run_as: app
-- t02: event CHECKs reject ends before starts, in_person without venue, online without URL,
--      public without public fee, published without published_at, kind 'party'.
BEGIN;
DO $$
DECLARE
  ins text := 'INSERT INTO dcab.events (slug, title, kind, audience, mode, venue_name, online_url, starts_at, ends_at,'
              ' fee_public_poisha, status, published_at) VALUES (%L, ''Test Event'', %L, %L, %L, %L, %L,'
              ' now() + interval ''2 days'', now() + %L::interval, %L, %L, %L)';
  ok boolean; s text;
BEGIN
  FOREACH s IN ARRAY ARRAY[
    format(ins, 'e-a', 'workshop', 'members_only', 'in_person', 'Hall', NULL, '1 day', NULL, 'draft', NULL),
    format(ins, 'e-b', 'workshop', 'members_only', 'in_person', NULL, NULL, '3 days', NULL, 'draft', NULL),
    format(ins, 'e-c', 'webinar', 'members_only', 'online', NULL, NULL, '3 days', NULL, 'draft', NULL),
    format(ins, 'e-d', 'workshop', 'public', 'in_person', 'Hall', NULL, '3 days', NULL, 'draft', NULL),
    format(ins, 'e-e', 'workshop', 'members_only', 'in_person', 'Hall', NULL, '3 days', NULL, 'published', NULL),
    format(ins, 'e-f', 'party', 'members_only', 'in_person', 'Hall', NULL, '3 days', NULL, 'draft', NULL),
    format(ins, 'e-g', 'webinar', 'members_only', 'online', NULL, 'http://x.com', '3 days', NULL, 'draft', NULL)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't02_event_checks: accepted: %', s; END IF;
  END LOOP;

  -- correct rows are accepted
  EXECUTE format(ins, 'e-ok1', 'agm', 'members_only', 'hybrid', 'Hall', 'https://meet.example.com/x', '3 days', NULL, 'published', now());
  EXECUTE format(ins, 'e-ok2', 'conference', 'public', 'in_person', 'Hall', NULL, '3 days', 150000, 'draft', NULL);
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t02_event_checks'; END $$;
