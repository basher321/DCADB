-- run_as: migrator
-- t12: even dcenter_migrator cannot delete a user or category that an application references.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; cat uuid; s text; ok boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t12@x.com', 'Guard Person', h) RETURNING id INTO uid;
  INSERT INTO dcab.membership_categories (code, name, fee_poisha, billing_period, validity_months)
  VALUES ('guard_cat', 'T12 Category', 1, 'annual', 12) RETURNING id INTO cat;
  INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name) VALUES (uid, cat, 'Guard Person');

  FOREACH s IN ARRAY ARRAY[
    format('DELETE FROM dcab.users WHERE id = %L', uid),
    format('DELETE FROM dcab.membership_categories WHERE id = %L', cat)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN foreign_key_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't12_migrator_guards: allowed: %', s; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t12_migrator_guards'; END $$;
