-- run_as: app
-- t08: refunds only on posted payments, never more than the amount in total, and never changed.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; staff uuid; inv uuid; inv2 uuid; posted uuid; pending uuid; r1 uuid; ok boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('f08@x.com', 'Refund Payer', h) RETURNING id INTO uid;
  INSERT INTO dcab.users (email, full_name, password_hash, role) VALUES ('f08s@x.com', 'Finance Staff', h, 'finance') RETURNING id INTO staff;
  INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (uid, 'donation', 'One', 10000) RETURNING id INTO inv;
  INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (uid, 'donation', 'Two', 10000) RETURNING id INTO inv2;
  INSERT INTO dcab.payments (invoice_id, method, amount_poisha, status, posted_at, verified_by, verified_at)
  VALUES (inv, 'cash', 10000, 'posted', now(), staff, now()) RETURNING id INTO posted;
  INSERT INTO dcab.payments (invoice_id, method, amount_poisha, external_txn_id)
  VALUES (inv2, 'nagad_manual', 10000, 'NG998877') RETURNING id INTO pending;

  ok := false;
  BEGIN
    INSERT INTO dcab.refunds (payment_id, amount_poisha, reason, method, approved_by) VALUES (pending, 100, 'Test', 'cash', staff);
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'payment is not posted' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't08_refunds: refund on pending payment accepted'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.refunds (payment_id, amount_poisha, reason, method, approved_by) VALUES (posted, 10001, 'Too much', 'cash', staff);
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'refund exceeds payment' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't08_refunds: refund above amount accepted'; END IF;

  INSERT INTO dcab.refunds (payment_id, amount_poisha, reason, method, approved_by)
  VALUES (posted, 6000, 'Partial', 'cash', staff) RETURNING id INTO r1;
  INSERT INTO dcab.refunds (payment_id, amount_poisha, reason, method, approved_by) VALUES (posted, 4000, 'Rest', 'cash', staff);
  ok := false;
  BEGIN
    INSERT INTO dcab.refunds (payment_id, amount_poisha, reason, method, approved_by) VALUES (posted, 1, 'One more', 'cash', staff);
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'refund exceeds payment' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't08_refunds: refunds above total accepted'; END IF;

  ok := false;
  BEGIN
    UPDATE dcab.refunds SET amount_poisha = 1 WHERE id = r1;
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'refunds is append-only' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't08_refunds: refund changed'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t08_refunds'; END $$;
