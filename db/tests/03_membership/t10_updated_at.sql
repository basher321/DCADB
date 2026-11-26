-- run_as: app
-- t10: updated_at changes on UPDATE of each membership table; created_at does not.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  old timestamptz := '2000-01-01';
  uid uuid; cat uuid; app uuid; doc uuid; mem uuid; card uuid; cnt uuid;
  r record; c timestamptz; u timestamptz;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t10@x.com', 'Time Person', h) RETURNING id INTO uid;
  INSERT INTO dcab.membership_categories (code, name, fee_poisha, billing_period, validity_months, created_at, updated_at)
  VALUES ('time_cat', 'T10 Category', 1, 'annual', 12, old, old) RETURNING id INTO cat;
  INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name, created_at, updated_at)
  VALUES (uid, cat, 'Time Person', old, old) RETURNING id INTO app;
  INSERT INTO dcab.application_documents (application_id, kind, storage_key, original_filename, content_type, size_bytes, sha256, uploaded_by_user_id, created_at, updated_at)
  VALUES (app, 'photo', 't10/p.png', 'p.png', 'image/png', 5, repeat('c', 64), uid, old, old) RETURNING id INTO doc;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name, created_at, updated_at)
  VALUES ('DCAB-2099-0001', uid, cat, 'Time Person', old, old) RETURNING id INTO mem;
  INSERT INTO dcab.member_id_cards (member_id, verify_code, created_at, updated_at)
  VALUES (mem, repeat('t', 22), old, old) RETURNING id INTO card;
  INSERT INTO dcab.member_number_counters (year, created_at, updated_at) VALUES (2099, old, old) RETURNING id INTO cnt;

  UPDATE dcab.membership_categories SET sort_order = 9 WHERE id = cat;
  UPDATE dcab.membership_applications SET city = 'Dhaka' WHERE id = app;
  UPDATE dcab.application_documents SET original_filename = 'q.png' WHERE id = doc;
  UPDATE dcab.members SET city = 'Dhaka' WHERE id = mem;
  UPDATE dcab.member_id_cards SET valid_until = current_date WHERE id = card;
  UPDATE dcab.member_number_counters SET last_number = 5 WHERE id = cnt;

  FOR r IN SELECT * FROM (VALUES ('membership_categories', cat), ('membership_applications', app),
                                 ('application_documents', doc), ('members', mem),
                                 ('member_id_cards', card), ('member_number_counters', cnt)) v (t, rid) LOOP
    EXECUTE format('SELECT created_at, updated_at FROM dcab.%I WHERE id = $1', r.t) INTO c, u USING r.rid;
    IF u = old THEN RAISE EXCEPTION 't10_updated_at: %.updated_at did not change', r.t; END IF;
    IF c <> old THEN RAISE EXCEPTION 't10_updated_at: %.created_at changed', r.t; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t10_updated_at'; END $$;
