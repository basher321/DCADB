-- run_as: app
-- t04: one open application per user, one member per user, unique member_no, verify_code and
--      category code, one active ID card per member; a new application after rejection is allowed.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  u1 uuid; u2 uuid; rev uuid; cat uuid; a1 uuid; m1 uuid; m2 uuid; ok boolean; s text;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t04a@x.com', 'Unique One', h) RETURNING id INTO u1;
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t04b@x.com', 'Unique Two', h) RETURNING id INTO u2;
  INSERT INTO dcab.users (email, full_name, password_hash, role) VALUES ('t04r@x.com', 'Reviewer', h, 'admin') RETURNING id INTO rev;
  SELECT id INTO cat FROM dcab.membership_categories WHERE code = 'general';
  INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name)
  VALUES (u1, cat, 'Unique One') RETURNING id INTO a1;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name)
  VALUES ('DCAB-2099-0001', u1, cat, 'Unique One') RETURNING id INTO m1;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name)
  VALUES ('DCAB-2099-0002', u2, cat, 'Unique Two') RETURNING id INTO m2;
  INSERT INTO dcab.member_id_cards (member_id, verify_code) VALUES (m1, repeat('v', 22));

  FOREACH s IN ARRAY ARRAY[
    format('INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name) VALUES (%L, %L, ''Again'')', u1, cat),
    format('INSERT INTO dcab.members (member_no, user_id, category_id, display_name) VALUES (''DCAB-2099-0003'', %L, %L, ''Again'')', u1, cat),
    format('UPDATE dcab.members SET user_id = %L WHERE id = %L', u1, m2),
    format('INSERT INTO dcab.member_id_cards (member_id, verify_code) VALUES (%L, %L)', m1, repeat('w', 22)),
    format('INSERT INTO dcab.member_id_cards (member_id, verify_code) VALUES (%L, %L)', m2, repeat('v', 22)),
    'INSERT INTO dcab.membership_categories (code, name, fee_poisha, billing_period, validity_months) VALUES (''student'', ''Another'', 1, ''annual'', 12)',
    'INSERT INTO dcab.membership_categories (code, name, fee_poisha, billing_period, validity_months) VALUES (''another'', ''Student'', 1, ''annual'', 12)'] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN unique_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't04_unique: accepted: %', s; END IF;
  END LOOP;

  -- duplicate member_no (inserted by a third user)
  ok := false;
  BEGIN
    INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t04c@x.com', 'Unique Three', h);
    INSERT INTO dcab.members (member_no, user_id, category_id, display_name)
    SELECT 'DCAB-2099-0001', id, cat, 'Unique Three' FROM dcab.users WHERE email = 't04c@x.com';
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't04_unique: duplicate member_no accepted'; END IF;

  -- after rejection a new application is allowed; a replaced card frees the active slot
  UPDATE dcab.membership_applications
     SET status = 'rejected', submitted_at = now(), reviewed_by_user_id = rev, reviewed_at = now(),
         decision_note = 'Missing documents'
   WHERE id = a1;
  INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name) VALUES (u1, cat, 'Unique One');
  UPDATE dcab.member_id_cards SET status = 'replaced', revoked_at = now() WHERE member_id = m1;
  INSERT INTO dcab.member_id_cards (member_id, verify_code) VALUES (m1, repeat('x', 22));
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t04_unique'; END $$;
