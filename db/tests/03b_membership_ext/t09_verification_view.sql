-- run_as: app
-- t09: member_verification_v.is_valid: life member true; valid_until yesterday false;
--      suspended false; replaced card false. No email, phone or user_id column.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  today date := (now() AT TIME ZONE 'Asia/Dhaka')::date;
  life uuid; gen uuid; u uuid; m uuid; v boolean; leaked text;
BEGIN
  SELECT id INTO life FROM dcab.membership_categories WHERE code = 'life';
  SELECT id INTO gen FROM dcab.membership_categories WHERE code = 'general';

  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t09a@x.com', 'Life Member', h) RETURNING id INTO u;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name, joined_on, valid_until)
  VALUES ('DCAB-2099-0001', u, life, 'Life Member', today - 400, NULL) RETURNING id INTO m;
  INSERT INTO dcab.member_id_cards (member_id, verify_code) VALUES (m, 'lifelifelifelifelifeli');

  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t09b@x.com', 'Lapsed Member', h) RETURNING id INTO u;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name, joined_on, valid_until)
  VALUES ('DCAB-2099-0002', u, gen, 'Lapsed Member', today - 400, today - 1) RETURNING id INTO m;
  INSERT INTO dcab.member_id_cards (member_id, verify_code) VALUES (m, 'lapsedlapsedlapsedlaps');

  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t09c@x.com', 'Suspended Member', h) RETURNING id INTO u;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name, joined_on, valid_until, status)
  VALUES ('DCAB-2099-0003', u, gen, 'Suspended Member', today - 10, today + 300, 'suspended') RETURNING id INTO m;
  INSERT INTO dcab.member_id_cards (member_id, verify_code) VALUES (m, 'suspendedsuspendedsusp');

  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t09d@x.com', 'Card Member', h) RETURNING id INTO u;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name, joined_on, valid_until)
  VALUES ('DCAB-2099-0004', u, gen, 'Card Member', today - 10, today + 300) RETURNING id INTO m;
  INSERT INTO dcab.member_id_cards (member_id, verify_code, status, revoked_at) VALUES (m, 'replacedreplacedreplac', 'replaced', now());
  INSERT INTO dcab.member_id_cards (member_id, verify_code) VALUES (m, 'currentcurrentcurrentc');

  SELECT is_valid INTO v FROM dcab.member_verification_v WHERE verify_code = 'lifelifelifelifelifeli';
  IF v IS NOT TRUE THEN RAISE EXCEPTION 't09_verification_view: life member not valid'; END IF;
  SELECT is_valid INTO v FROM dcab.member_verification_v WHERE verify_code = 'lapsedlapsedlapsedlaps';
  IF v IS NOT FALSE THEN RAISE EXCEPTION 't09_verification_view: lapsed member valid'; END IF;
  SELECT is_valid INTO v FROM dcab.member_verification_v WHERE verify_code = 'suspendedsuspendedsusp';
  IF v IS NOT FALSE THEN RAISE EXCEPTION 't09_verification_view: suspended member valid'; END IF;
  SELECT is_valid INTO v FROM dcab.member_verification_v WHERE verify_code = 'replacedreplacedreplac';
  IF v IS NOT FALSE THEN RAISE EXCEPTION 't09_verification_view: replaced card valid'; END IF;
  SELECT is_valid INTO v FROM dcab.member_verification_v WHERE verify_code = 'currentcurrentcurrentc';
  IF v IS NOT TRUE THEN RAISE EXCEPTION 't09_verification_view: current card not valid'; END IF;

  SELECT string_agg(column_name::text, ', ') INTO leaked
  FROM information_schema.columns
  WHERE table_schema = 'dcab' AND table_name = 'member_verification_v'
    AND column_name IN ('email', 'phone', 'user_id');
  IF leaked IS NOT NULL THEN RAISE EXCEPTION 't09_verification_view: exposes %', leaked; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t09_verification_view'; END $$;
