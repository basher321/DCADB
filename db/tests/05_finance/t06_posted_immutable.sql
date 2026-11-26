-- run_as: app
-- t06: a posted payment cannot be changed in any way.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; staff uuid; inv uuid; pay uuid; s text; ok boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('f06@x.com', 'Posted Payer', h) RETURNING id INTO uid;
  INSERT INTO dcab.users (email, full_name, password_hash, role) VALUES ('f06s@x.com', 'Finance Staff', h, 'finance') RETURNING id INTO staff;
  INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (uid, 'donation', 'Donation', 2000) RETURNING id INTO inv;
  INSERT INTO dcab.payments (invoice_id, method, amount_poisha, status, posted_at, verified_by, verified_at)
  VALUES (inv, 'cash', 2000, 'posted', now(), staff, now()) RETURNING id INTO pay;

  FOREACH s IN ARRAY ARRAY[
    format('UPDATE dcab.payments SET note = ''edited'' WHERE id = %L', pay),
    format('UPDATE dcab.payments SET status = ''rejected'', posted_at = NULL, failure_reason = ''x'' WHERE id = %L', pay),
    format('UPDATE dcab.payments SET amount_poisha = 1 WHERE id = %L', pay)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN OTHERS THEN
      IF SQLERRM = 'posted payment cannot change' THEN ok := true; ELSE RAISE; END IF;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't06_posted_immutable: allowed: %', s; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t06_posted_immutable'; END $$;
