-- run_as: app
-- t07: check-in once succeeds; a second check-in for the same registration fails; a check-in
--      cannot be updated.
BEGIN;
DO $$
DECLARE ev uuid; reg uuid; att uuid; ok boolean;
BEGIN
  INSERT INTO dcab.events (slug, title, kind, audience, mode, venue_name, starts_at, ends_at, fee_public_poisha, status, published_at)
  VALUES ('t07-event', 'Check-in Event', 'conference', 'public', 'in_person', 'Hall',
          now() + interval '2 days', now() + interval '3 days', 0, 'published', now()) RETURNING id INTO ev;
  INSERT INTO dcab.event_registrations (event_id, guest_name, guest_email, ticket_code, status, fee_poisha, confirmed_at)
  VALUES (ev, 'Arriving Guest', 'arrive@x.com', 'EEEEEEEEE2', 'confirmed', 0, now()) RETURNING id INTO reg;
  INSERT INTO dcab.event_attendance (registration_id, method) VALUES (reg, 'qr_scan') RETURNING id INTO att;

  ok := false;
  BEGIN
    INSERT INTO dcab.event_attendance (registration_id, method) VALUES (reg, 'manual');
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't07_check_in: second check-in accepted'; END IF;

  ok := false;
  BEGIN
    UPDATE dcab.event_attendance SET method = 'manual' WHERE id = att;
  EXCEPTION WHEN insufficient_privilege THEN ok := true;
            WHEN OTHERS THEN
              IF SQLERRM = 'event_attendance is append-only' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't07_check_in: check-in updated'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t07_check_in'; END $$;
