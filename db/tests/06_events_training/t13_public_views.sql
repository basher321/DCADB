-- run_as: app
-- t13: event_public_v has no online_url column and hides drafts; seats_left is 7 for an
--      event with capacity 10 and 3 confirmed; course_public_v hides drafts too.
BEGIN;
DO $$
DECLARE ev uuid; seats int; n int; leaked text; i int;
BEGIN
  INSERT INTO dcab.events (slug, title, kind, audience, mode, venue_name, online_url, starts_at, ends_at, capacity,
                           fee_public_poisha, status, published_at)
  VALUES ('t13-hybrid', 'Hybrid Summit', 'conference', 'public', 'hybrid', 'Hall', 'https://meet.example.com/secret',
          now() + interval '2 days', now() + interval '3 days', 10, 0, 'published', now()) RETURNING id INTO ev;
  INSERT INTO dcab.events (slug, title, kind, mode, venue_name, starts_at, ends_at, status)
  VALUES ('t13-draft', 'Draft Summit', 'conference', 'in_person', 'Hall',
          now() + interval '2 days', now() + interval '3 days', 'draft');
  INSERT INTO dcab.training_courses (slug, title, mode, status) VALUES ('t13-draft-course', 'Draft Course', 'online', 'draft');
  FOR i IN 2 .. 4 LOOP
    INSERT INTO dcab.event_registrations (event_id, guest_name, guest_email, ticket_code, status, fee_poisha, confirmed_at)
    VALUES (ev, 'Guest ' || i, 'g' || i || '@x.com', 'GGGGGGGGG' || i, 'confirmed', 0, now());
  END LOOP;

  SELECT seats_left INTO seats FROM dcab.event_public_v WHERE id = ev;
  IF seats IS DISTINCT FROM 7 THEN RAISE EXCEPTION 't13_public_views: seats_left % instead of 7', seats; END IF;
  SELECT count(*) INTO n FROM dcab.event_public_v WHERE slug = 't13-draft';
  IF n <> 0 THEN RAISE EXCEPTION 't13_public_views: draft event shown'; END IF;
  SELECT count(*) INTO n FROM dcab.course_public_v WHERE slug = 't13-draft-course';
  IF n <> 0 THEN RAISE EXCEPTION 't13_public_views: draft course shown'; END IF;

  SELECT string_agg(table_name || '.' || column_name, ', ') INTO leaked FROM information_schema.columns
  WHERE table_schema = 'dcab' AND table_name IN ('event_public_v', 'course_public_v')
    AND column_name IN ('online_url', 'created_by', 'updated_by');
  IF leaked IS NOT NULL THEN RAISE EXCEPTION 't13_public_views: exposes %', leaked; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t13_public_views'; END $$;
