-- run_as: app
-- t04: a new application gets APP-<year>-NNNNN and the category's fee; a later fee change
--      leaves it unchanged; two applications get different numbers.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  y text := to_char(now() AT TIME ZONE 'Asia/Dhaka', 'YYYY');
  u1 uuid; u2 uuid; cat uuid; a1 uuid; no1 text; no2 text; fee bigint;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t04x1@x.com', 'Number One', h) RETURNING id INTO u1;
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t04x2@x.com', 'Number Two', h) RETURNING id INTO u2;
  SELECT id INTO cat FROM dcab.membership_categories WHERE code = 'professional';
  INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name)
  VALUES (u1, cat, 'Number One') RETURNING id, application_no, fee_poisha INTO a1, no1, fee;
  INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name)
  VALUES (u2, cat, 'Number Two') RETURNING application_no INTO no2;

  IF no1 !~ ('^APP-' || y || '-[0-9]{5}$') THEN RAISE EXCEPTION 't04_application_no_fee: bad number %', no1; END IF;
  IF no1 = no2 THEN RAISE EXCEPTION 't04_application_no_fee: two applications share %', no1; END IF;
  IF fee <> 200000 THEN RAISE EXCEPTION 't04_application_no_fee: fee % instead of 200000', fee; END IF;

  UPDATE dcab.membership_categories SET fee_poisha = 0 WHERE id = cat;
  SELECT fee_poisha INTO fee FROM dcab.membership_applications WHERE id = a1;
  IF fee <> 200000 THEN RAISE EXCEPTION 't04_application_no_fee: fee changed to % with the category', fee; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t04_application_no_fee'; END $$;
