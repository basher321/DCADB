-- run_as: app
-- t04: receipts only for posted payments, one per payment, RCPT-<year>-NNNNN, never changed
--      except filling the PDF once.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  y text := to_char(now() AT TIME ZONE 'Asia/Dhaka', 'YYYY');
  uid uuid; staff uuid; inv uuid; inv2 uuid; posted uuid; pending uuid; rc uuid; no text; ok boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('n04@x.com', 'Receipt Payer', h) RETURNING id INTO uid;
  INSERT INTO dcab.users (email, full_name, password_hash, role) VALUES ('n04s@x.com', 'Finance Staff', h, 'finance') RETURNING id INTO staff;
  INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (uid, 'donation', 'One', 500) RETURNING id INTO inv;
  INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (uid, 'donation', 'Two', 500) RETURNING id INTO inv2;
  INSERT INTO dcab.payments (invoice_id, method, amount_poisha, status, posted_at, verified_by, verified_at)
  VALUES (inv, 'cash', 500, 'posted', now(), staff, now()) RETURNING id INTO posted;
  INSERT INTO dcab.payments (invoice_id, method, amount_poisha, external_txn_id)
  VALUES (inv2, 'bkash_manual', 500, 'N04PENDING') RETURNING id INTO pending;

  ok := false;
  BEGIN
    INSERT INTO dcab.receipts (payment_id) VALUES (pending);
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'payment is not posted' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't04_receipts: receipt for a pending payment'; END IF;

  INSERT INTO dcab.receipts (payment_id) VALUES (posted) RETURNING id, receipt_no INTO rc, no;
  IF no !~ ('^RCPT-' || y || '-[0-9]{5}$') THEN RAISE EXCEPTION 't04_receipts: bad receipt_no %', no; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.receipts (payment_id) VALUES (posted);
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't04_receipts: second receipt for one payment'; END IF;

  ok := false;
  BEGIN
    UPDATE dcab.receipts SET issued_at = now() - interval '1 day' WHERE id = rc;
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'receipts is append-only' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't04_receipts: receipt changed'; END IF;

  UPDATE dcab.receipts SET pdf_storage_key = 'receipts/r.pdf', pdf_sha256 = repeat('a', 64) WHERE id = rc;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t04_receipts'; END $$;
