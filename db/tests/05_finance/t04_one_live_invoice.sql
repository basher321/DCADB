-- run_as: app
-- t04: one open or paid invoice per application, membership period and change request;
--      after cancelling, a new one is allowed.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; gen uuid; pro uuid; app uuid; mem uuid; per uuid; req uuid; i1 uuid; ok boolean; s text;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('f04@x.com', 'Live Invoice', h) RETURNING id INTO uid;
  SELECT id INTO gen FROM dcab.membership_categories WHERE code = 'general';
  SELECT id INTO pro FROM dcab.membership_categories WHERE code = 'professional';
  INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name)
  VALUES (uid, gen, 'Live Invoice') RETURNING id INTO app;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name)
  VALUES ('DCAB-2099-0001', uid, gen, 'Live Invoice') RETURNING id INTO mem;
  INSERT INTO dcab.membership_periods (member_id, category_id, period_start, period_end, fee_poisha, source)
  VALUES (mem, gen, '2099-01-01', '2099-12-31', 100000, 'renewal') RETURNING id INTO per;
  INSERT INTO dcab.membership_change_requests (member_id, from_category_id, to_category_id)
  VALUES (mem, gen, pro) RETURNING id INTO req;

  INSERT INTO dcab.invoices (user_id, purpose, application_id, description, total_poisha)
  VALUES (uid, 'application_fee', app, 'Application fee', 100000) RETURNING id INTO i1;
  INSERT INTO dcab.invoices (user_id, member_id, purpose, membership_period_id, description, total_poisha)
  VALUES (uid, mem, 'renewal_fee', per, 'Renewal 2099', 100000);
  INSERT INTO dcab.invoices (user_id, member_id, purpose, change_request_id, description, total_poisha)
  VALUES (uid, mem, 'upgrade_fee', req, 'Upgrade', 100000);

  FOREACH s IN ARRAY ARRAY[
    format('INSERT INTO dcab.invoices (user_id, purpose, application_id, description, total_poisha) VALUES (%L, ''application_fee'', %L, ''Again'', 100000)', uid, app),
    format('INSERT INTO dcab.invoices (user_id, purpose, membership_period_id, description, total_poisha) VALUES (%L, ''renewal_fee'', %L, ''Again'', 100000)', uid, per),
    format('INSERT INTO dcab.invoices (user_id, purpose, change_request_id, description, total_poisha) VALUES (%L, ''upgrade_fee'', %L, ''Again'', 100000)', uid, req)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN unique_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't04_one_live_invoice: accepted: %', s; END IF;
  END LOOP;

  UPDATE dcab.invoices SET status = 'cancelled', cancelled_at = now() WHERE id = i1;
  INSERT INTO dcab.invoices (user_id, purpose, application_id, description, total_poisha)
  VALUES (uid, 'application_fee', app, 'Application fee, reissued', 100000);
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t04_one_live_invoice'; END $$;
