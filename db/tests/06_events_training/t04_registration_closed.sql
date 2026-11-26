-- run_as: app
-- t04: registration for a draft event, an ended event, and after registration_closes_at each
--      fail with 'registration is closed'.
BEGIN;
DO $$
DECLARE draft uuid; ended uuid; closed uuid; e uuid; ok boolean; i int := 0;
BEGIN
  INSERT INTO dcab.events (slug, title, kind, audience, mode, venue_name, starts_at, ends_at, fee_public_poisha, status)
  VALUES ('t04-draft', 'Draft Event', 'seminar', 'public', 'in_person', 'Hall',
          now() + interval '2 days', now() + interval '3 days', 0, 'draft') RETURNING id INTO draft;
  INSERT INTO dcab.events (slug, title, kind, audience, mode, venue_name, starts_at, ends_at, fee_public_poisha, status, published_at)
  VALUES ('t04-ended', 'Ended Event', 'seminar', 'public', 'in_person', 'Hall',
          now() - interval '3 days', now() - interval '2 days', 0, 'published', now() - interval '10 days') RETURNING id INTO ended;
  INSERT INTO dcab.events (slug, title, kind, audience, mode, venue_name, starts_at, ends_at, registration_opens_at,
                           registration_closes_at, fee_public_poisha, status, published_at)
  VALUES ('t04-closed', 'Closed Event', 'seminar', 'public', 'in_person', 'Hall',
          now() + interval '2 days', now() + interval '3 days', now() - interval '5 days', now() - interval '1 hour',
          0, 'published', now()) RETURNING id INTO closed;

  FOREACH e IN ARRAY ARRAY[draft, ended, closed] LOOP
    i := i + 1;
    ok := false;
    BEGIN
      INSERT INTO dcab.event_registrations (event_id, guest_name, guest_email, ticket_code, status, fee_poisha)
      VALUES (e, 'Late Guest', 'late@x.com', 'BBBBBBBBB' || (i + 1)::text, 'pending_payment', 0);
    EXCEPTION WHEN OTHERS THEN
      IF SQLERRM = 'registration is closed' THEN ok := true; ELSE RAISE; END IF;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't04_registration_closed: registration accepted for event %', i; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t04_registration_closed'; END $$;
