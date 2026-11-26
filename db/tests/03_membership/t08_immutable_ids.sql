-- run_as: app
-- t08: member_no and verify_code cannot be changed once written; other columns still update.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; cat uuid; mem uuid; card uuid; ok boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t08@x.com', 'Fixed Person', h) RETURNING id INTO uid;
  SELECT id INTO cat FROM dcab.membership_categories WHERE code = 'life';
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name)
  VALUES ('DCAB-2099-0001', uid, cat, 'Fixed Person') RETURNING id INTO mem;
  INSERT INTO dcab.member_id_cards (member_id, verify_code) VALUES (mem, repeat('k', 22)) RETURNING id INTO card;

  ok := false;
  BEGIN
    UPDATE dcab.members SET member_no = 'DCAB-2099-0002' WHERE id = mem;
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'member_no cannot change' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't08_immutable_ids: member_no was changed'; END IF;

  ok := false;
  BEGIN
    UPDATE dcab.member_id_cards SET verify_code = repeat('m', 22) WHERE id = card;
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'verify_code cannot change' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't08_immutable_ids: verify_code was changed'; END IF;

  UPDATE dcab.members SET city = 'Dhaka', member_no = member_no WHERE id = mem;
  UPDATE dcab.member_id_cards SET status = 'revoked', revoked_at = now(), revoke_reason = 'Lost' WHERE id = card;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t08_immutable_ids'; END $$;
