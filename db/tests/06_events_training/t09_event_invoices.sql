-- run_as: app
-- t09: an event_fee invoice needs event_registration_id; with it, it succeeds; a second open
--      invoice for the same registration fails. Same rule for training_fee.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; ev uuid; reg uuid; course uuid; enr uuid; ok boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('e09@x.com', 'Paying Guest', h) RETURNING id INTO uid;
  INSERT INTO dcab.events (slug, title, kind, audience, mode, venue_name, starts_at, ends_at, fee_public_poisha, status, published_at)
  VALUES ('t09-event', 'Paid Conference', 'conference', 'public', 'in_person', 'Hall',
          now() + interval '2 days', now() + interval '3 days', 150000, 'published', now()) RETURNING id INTO ev;
  INSERT INTO dcab.event_registrations (event_id, user_id, ticket_code, status, fee_poisha)
  VALUES (ev, uid, 'FFFFFFFFF2', 'pending_payment', 150000) RETURNING id INTO reg;
  INSERT INTO dcab.training_courses (slug, title, mode, fee_public_poisha, status, published_at)
  VALUES ('t09-course', 'Paid Course', 'online', 200000, 'published', now()) RETURNING id INTO course;
  INSERT INTO dcab.training_enrolments (course_id, user_id, status, fee_poisha)
  VALUES (course, uid, 'pending_payment', 200000) RETURNING id INTO enr;

  ok := false;
  BEGIN
    INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (uid, 'event_fee', 'Conference', 150000);
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't09_event_invoices: event_fee without registration accepted'; END IF;
  ok := false;
  BEGIN
    INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (uid, 'training_fee', 'Course', 200000);
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't09_event_invoices: training_fee without enrolment accepted'; END IF;

  INSERT INTO dcab.invoices (user_id, purpose, event_registration_id, description, total_poisha)
  VALUES (uid, 'event_fee', reg, 'Conference', 150000);
  INSERT INTO dcab.invoices (user_id, purpose, training_enrolment_id, description, total_poisha)
  VALUES (uid, 'training_fee', enr, 'Course', 200000);

  ok := false;
  BEGIN
    INSERT INTO dcab.invoices (user_id, purpose, event_registration_id, description, total_poisha)
    VALUES (uid, 'event_fee', reg, 'Conference again', 150000);
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't09_event_invoices: second open invoice for one registration accepted'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t09_event_invoices'; END $$;
