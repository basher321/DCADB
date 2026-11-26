-- run_as: app
-- t11: updated_at changes on UPDATE of the three new tables; created_at does not.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  old timestamptz := '2000-01-01';
  uid uuid; gen uuid; pro uuid; mem uuid; seq uuid; per uuid; req uuid;
  r record; c timestamptz; u timestamptz;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t11x@x.com', 'Time Member', h) RETURNING id INTO uid;
  SELECT id INTO gen FROM dcab.membership_categories WHERE code = 'general';
  SELECT id INTO pro FROM dcab.membership_categories WHERE code = 'professional';
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name)
  VALUES ('DCAB-2099-0001', uid, gen, 'Time Member') RETURNING id INTO mem;
  INSERT INTO dcab.number_sequences (scope, created_at, updated_at) VALUES ('test:2099', old, old) RETURNING id INTO seq;
  INSERT INTO dcab.membership_periods (member_id, category_id, period_start, period_end, fee_poisha, source, created_at, updated_at)
  VALUES (mem, gen, '2099-01-01', '2099-12-31', 100000, 'application', old, old) RETURNING id INTO per;
  INSERT INTO dcab.membership_change_requests (member_id, from_category_id, to_category_id, created_at, updated_at)
  VALUES (mem, gen, pro, old, old) RETURNING id INTO req;

  UPDATE dcab.number_sequences SET last_value = 7 WHERE id = seq;
  UPDATE dcab.membership_periods SET status = 'active' WHERE id = per;
  UPDATE dcab.membership_change_requests SET note = 'Please upgrade' WHERE id = req;

  FOR r IN SELECT * FROM (VALUES ('number_sequences', seq), ('membership_periods', per),
                                 ('membership_change_requests', req)) v (t, rid) LOOP
    EXECUTE format('SELECT created_at, updated_at FROM dcab.%I WHERE id = $1', r.t) INTO c, u USING r.rid;
    IF u = old THEN RAISE EXCEPTION 't11_updated_at: %.updated_at did not change', r.t; END IF;
    IF c <> old THEN RAISE EXCEPTION 't11_updated_at: %.created_at changed', r.t; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t11_updated_at'; END $$;
