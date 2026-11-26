-- run_as: app
-- t06: the same user twice on one event fails; the same guest email twice (any case) fails;
--      after cancelling, registering again succeeds.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; ev uuid; r1 uuid; ok boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('e06@x.com', 'Repeat Person', h) RETURNING id INTO uid;
  INSERT INTO dcab.events (slug, title, kind, audience, mode, venue_name, starts_at, ends_at, fee_public_poisha, status, published_at)
  VALUES ('t06-event', 'Repeat Event', 'networking', 'public', 'in_person', 'Hall',
          now() + interval '2 days', now() + interval '3 days', 0, 'published', now()) RETURNING id INTO ev;
  INSERT INTO dcab.event_registrations (event_id, user_id, ticket_code, status, fee_poisha, confirmed_at)
  VALUES (ev, uid, 'DDDDDDDDD2', 'confirmed', 0, now()) RETURNING id INTO r1;
  INSERT INTO dcab.event_registrations (event_id, guest_name, guest_email, ticket_code, status, fee_poisha, confirmed_at)
  VALUES (ev, 'Guest Repeat', 'Repeat@X.com', 'DDDDDDDDD3', 'confirmed', 0, now());

  ok := false;
  BEGIN
    INSERT INTO dcab.event_registrations (event_id, user_id, ticket_code, status, fee_poisha, confirmed_at)
    VALUES (ev, uid, 'DDDDDDDDD4', 'confirmed', 0, now());
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't06_once_per_event: same user registered twice'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.event_registrations (event_id, guest_name, guest_email, ticket_code, status, fee_poisha, confirmed_at)
    VALUES (ev, 'Guest Repeat', 'repeat@x.com', 'DDDDDDDDD5', 'confirmed', 0, now());
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't06_once_per_event: same guest email registered twice'; END IF;

  UPDATE dcab.event_registrations SET status = 'cancelled', confirmed_at = NULL, cancelled_at = now() WHERE id = r1;
  INSERT INTO dcab.event_registrations (event_id, user_id, ticket_code, status, fee_poisha, confirmed_at)
  VALUES (ev, uid, 'DDDDDDDDD6', 'confirmed', 0, now());
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t06_once_per_event'; END $$;
