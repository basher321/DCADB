-- run_as: app
-- t03: capacity 2: two registrations succeed, the third fails with 'event is full'; after
--      cancelling one, a new one succeeds; a waitlisted entry may wait but not be confirmed.
BEGIN;
DO $$
DECLARE ev uuid; r1 uuid; w uuid; ok boolean;
BEGIN
  INSERT INTO dcab.events (slug, title, kind, audience, mode, venue_name, starts_at, ends_at, capacity,
                           fee_public_poisha, status, published_at)
  VALUES ('t03-event', 'Capacity Event', 'workshop', 'public', 'in_person', 'Hall',
          now() + interval '2 days', now() + interval '3 days', 2, 0, 'published', now()) RETURNING id INTO ev;
  INSERT INTO dcab.event_registrations (event_id, guest_name, guest_email, ticket_code, status, fee_poisha, confirmed_at)
  VALUES (ev, 'Guest One', 'g1@x.com', 'AAAAAAAAA2', 'confirmed', 0, now()) RETURNING id INTO r1;
  INSERT INTO dcab.event_registrations (event_id, guest_name, guest_email, ticket_code, status, fee_poisha)
  VALUES (ev, 'Guest Two', 'g2@x.com', 'AAAAAAAAA3', 'pending_payment', 0);

  ok := false;
  BEGIN
    INSERT INTO dcab.event_registrations (event_id, guest_name, guest_email, ticket_code, status, fee_poisha, confirmed_at)
    VALUES (ev, 'Guest Three', 'g3@x.com', 'AAAAAAAAA4', 'confirmed', 0, now());
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'event is full' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't03_capacity: third registration accepted'; END IF;

  INSERT INTO dcab.event_registrations (event_id, guest_name, guest_email, ticket_code, status, fee_poisha)
  VALUES (ev, 'Guest Wait', 'gw@x.com', 'AAAAAAAAA5', 'waitlisted', 0) RETURNING id INTO w;
  ok := false;
  BEGIN
    UPDATE dcab.event_registrations SET status = 'confirmed', confirmed_at = now() WHERE id = w;
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'event is full' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't03_capacity: waitlisted confirmed past capacity'; END IF;

  UPDATE dcab.event_registrations SET status = 'cancelled', confirmed_at = NULL, cancelled_at = now() WHERE id = r1;
  UPDATE dcab.event_registrations SET status = 'confirmed', confirmed_at = now() WHERE id = w;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t03_capacity'; END $$;
