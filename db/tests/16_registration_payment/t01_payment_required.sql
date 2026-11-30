-- run_as: app
-- t01 (DB-20, migration 0025): membership types ask for payment by default; a new application in a
--     type without payment gets fee 0, one in a paying type gets the type's fee, and the type keeps
--     its fee amount while payment is off.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  u1 uuid; u2 uuid; cat uuid; fee bigint;
BEGIN
  INSERT INTO dcab.membership_categories (code, name, fee_poisha, billing_period, validity_months)
  VALUES ('paytest_free', 'Pay test free', 150000, 'annual', 12) RETURNING id INTO cat;
  IF NOT (SELECT payment_required FROM dcab.membership_categories WHERE id = cat) THEN
    RAISE EXCEPTION 't01_payment_required: a new type does not ask for payment by default';
  END IF;

  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t01pay1@x.com', 'Pay One', h) RETURNING id INTO u1;
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t01pay2@x.com', 'Pay Two', h) RETURNING id INTO u2;
  INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name)
  VALUES (u1, cat, 'Pay One') RETURNING fee_poisha INTO fee;
  IF fee <> 150000 THEN RAISE EXCEPTION 't01_payment_required: paying type gave fee %', fee; END IF;

  UPDATE dcab.membership_categories SET payment_required = false WHERE id = cat;
  INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name)
  VALUES (u2, cat, 'Pay Two') RETURNING fee_poisha INTO fee;
  IF fee <> 0 THEN RAISE EXCEPTION 't01_payment_required: no-payment type gave fee %', fee; END IF;
  IF (SELECT fee_poisha FROM dcab.membership_categories WHERE id = cat) <> 150000 THEN
    RAISE EXCEPTION 't01_payment_required: the type lost its fee amount';
  END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t01_payment_required'; END $$;
