-- run_as: app
-- t05: posting a payment: wrong amount fails; posting marks the invoice paid; a second posted
--      payment fails; a paid invoice cannot change; an invoice cannot be marked paid by hand.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; staff uuid; inv uuid; inv2 uuid; st text; paid timestamptz; ok boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('f05@x.com', 'Payer Person', h) RETURNING id INTO uid;
  INSERT INTO dcab.users (email, full_name, password_hash, role) VALUES ('f05s@x.com', 'Finance Staff', h, 'finance') RETURNING id INTO staff;
  INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (uid, 'donation', 'Donation', 100000) RETURNING id INTO inv;
  INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (uid, 'donation', 'Second', 5000) RETURNING id INTO inv2;

  ok := false;
  BEGIN
    INSERT INTO dcab.payments (invoice_id, method, amount_poisha, status, posted_at) VALUES (inv, 'cash', 99999, 'posted', now());
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'payment amount must equal invoice total' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't05_posting: wrong amount posted'; END IF;

  INSERT INTO dcab.payments (invoice_id, method, amount_poisha, external_txn_id, submitted_by)
  VALUES (inv, 'bkash_manual', 100000, 'BK7A1B2C3D', uid);
  UPDATE dcab.payments SET status = 'posted', posted_at = now(), verified_by = staff, verified_at = now()
   WHERE invoice_id = inv;
  SELECT status, paid_at INTO st, paid FROM dcab.invoices WHERE id = inv;
  IF st <> 'paid' OR paid IS NULL THEN RAISE EXCEPTION 't05_posting: invoice not marked paid (%)', st; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.payments (invoice_id, method, amount_poisha, status, posted_at, verified_by, verified_at)
    VALUES (inv, 'cash', 100000, 'posted', now(), staff, now());
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'invoice is not open' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't05_posting: second payment posted'; END IF;

  ok := false;
  BEGIN
    UPDATE dcab.invoices SET description = 'Changed' WHERE id = inv;
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'paid invoice cannot change' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't05_posting: paid invoice changed'; END IF;

  ok := false;
  BEGIN
    UPDATE dcab.invoices SET status = 'paid', paid_at = now() WHERE id = inv2;
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'invoice is paid only by a posted payment' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't05_posting: invoice marked paid by hand'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t05_posting'; END $$;
