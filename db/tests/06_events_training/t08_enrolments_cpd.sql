-- run_as: app
-- t08: enrolment: duplicate fails; course capacity is enforced; CPD points on a non-completed
--      enrolment fail; cpd_summary_v sums completed courses only.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  u1 uuid; u2 uuid; u3 uuid; c1 uuid; c2 uuid; e1 uuid; ok boolean; pts bigint; cnt bigint;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('e08a@x.com', 'Learner One', h) RETURNING id INTO u1;
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('e08b@x.com', 'Learner Two', h) RETURNING id INTO u2;
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('e08c@x.com', 'Learner Three', h) RETURNING id INTO u3;
  INSERT INTO dcab.training_courses (slug, title, cpd_points, mode, capacity, fee_public_poisha, status, published_at)
  VALUES ('t08-dc-basics', 'Data Center Basics', 10, 'online', 2, 500000, 'published', now()) RETURNING id INTO c1;
  INSERT INTO dcab.training_courses (slug, title, cpd_points, mode, fee_public_poisha, status, published_at)
  VALUES ('t08-cooling', 'Cooling Systems', 6, 'online', 300000, 'published', now()) RETURNING id INTO c2;

  INSERT INTO dcab.training_enrolments (course_id, user_id, status, fee_poisha, enrolled_at)
  VALUES (c1, u1, 'enrolled', 500000, now()) RETURNING id INTO e1;
  ok := false;
  BEGIN
    INSERT INTO dcab.training_enrolments (course_id, user_id, status, fee_poisha) VALUES (c1, u1, 'pending_payment', 500000);
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't08_enrolments_cpd: duplicate enrolment accepted'; END IF;

  INSERT INTO dcab.training_enrolments (course_id, user_id, status, fee_poisha) VALUES (c1, u2, 'pending_payment', 500000);
  ok := false;
  BEGIN
    INSERT INTO dcab.training_enrolments (course_id, user_id, status, fee_poisha) VALUES (c1, u3, 'pending_payment', 500000);
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'course is full' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't08_enrolments_cpd: course capacity not enforced'; END IF;

  ok := false;
  BEGIN
    UPDATE dcab.training_enrolments SET cpd_points_awarded = 10 WHERE id = e1;
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't08_enrolments_cpd: CPD points on a non-completed enrolment'; END IF;

  UPDATE dcab.training_enrolments SET status = 'completed', completed_at = now(), cpd_points_awarded = 10 WHERE id = e1;
  INSERT INTO dcab.training_enrolments (course_id, user_id, status, fee_poisha, enrolled_at) VALUES (c2, u1, 'enrolled', 300000, now());

  SELECT courses_completed, cpd_points INTO cnt, pts FROM dcab.cpd_summary_v
  WHERE user_id = u1 AND year = extract(year FROM now() AT TIME ZONE 'Asia/Dhaka')::integer;
  IF cnt IS DISTINCT FROM 1 OR pts IS DISTINCT FROM 10 THEN
    RAISE EXCEPTION 't08_enrolments_cpd: summary gives % courses, % points', cnt, pts;
  END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t08_enrolments_cpd'; END $$;
