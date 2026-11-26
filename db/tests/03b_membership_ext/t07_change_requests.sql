-- run_as: app
-- t07: upgrade requests: same category rejected, approved without decider rejected,
--      second open request for one member rejected; a new one is allowed after cancelling.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; gen uuid; pro uuid; mem uuid; req uuid; ok boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t07x@x.com', 'Upgrade Person', h) RETURNING id INTO uid;
  SELECT id INTO gen FROM dcab.membership_categories WHERE code = 'general';
  SELECT id INTO pro FROM dcab.membership_categories WHERE code = 'professional';
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name)
  VALUES ('DCAB-2099-0001', uid, gen, 'Upgrade Person') RETURNING id INTO mem;

  ok := false;
  BEGIN
    INSERT INTO dcab.membership_change_requests (member_id, from_category_id, to_category_id) VALUES (mem, gen, gen);
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't07_change_requests: request to the same category accepted'; END IF;

  INSERT INTO dcab.membership_change_requests (member_id, from_category_id, to_category_id)
  VALUES (mem, gen, pro) RETURNING id INTO req;

  ok := false;
  BEGIN
    UPDATE dcab.membership_change_requests SET status = 'approved' WHERE id = req;
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't07_change_requests: approved without decider accepted'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.membership_change_requests (member_id, from_category_id, to_category_id) VALUES (mem, gen, pro);
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't07_change_requests: second open request accepted'; END IF;

  UPDATE dcab.membership_change_requests SET status = 'cancelled' WHERE id = req;
  INSERT INTO dcab.membership_change_requests (member_id, from_category_id, to_category_id) VALUES (mem, gen, pro);
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t07_change_requests'; END $$;
