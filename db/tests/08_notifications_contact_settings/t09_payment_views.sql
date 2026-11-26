-- run_as: app
-- t09: member_payments_v shows a user's invoice with its posted payment and receipt (and an
--      open invoice without one); finance_daily_v grows by exactly the new posted amount.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  today date := (now() AT TIME ZONE 'Asia/Dhaka')::date;
  uid uuid; staff uuid; inv uuid; pay uuid; before_amt bigint; after_amt bigint; r record; n int;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('n09@x.com', 'View Payer', h) RETURNING id INTO uid;
  INSERT INTO dcab.users (email, full_name, password_hash, role) VALUES ('n09s@x.com', 'Finance Staff', h, 'finance') RETURNING id INTO staff;
  SELECT COALESCE(sum(amount_poisha), 0) INTO before_amt FROM dcab.finance_daily_v WHERE day = today AND method = 'cash';

  INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (uid, 'donation', 'Paid one', 7700) RETURNING id INTO inv;
  INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (uid, 'donation', 'Open one', 100);
  INSERT INTO dcab.payments (invoice_id, method, amount_poisha, status, posted_at, verified_by, verified_at)
  VALUES (inv, 'cash', 7700, 'posted', now(), staff, now()) RETURNING id INTO pay;
  INSERT INTO dcab.receipts (payment_id) VALUES (pay);

  SELECT count(*) INTO n FROM dcab.member_payments_v WHERE user_id = uid;
  IF n <> 2 THEN RAISE EXCEPTION 't09_payment_views: % rows instead of 2', n; END IF;
  SELECT * INTO r FROM dcab.member_payments_v WHERE invoice_id = inv;
  IF r.invoice_status <> 'paid' OR r.payment_amount_poisha <> 7700 OR r.receipt_no IS NULL THEN
    RAISE EXCEPTION 't09_payment_views: paid row incomplete';
  END IF;

  SELECT COALESCE(sum(amount_poisha), 0) INTO after_amt FROM dcab.finance_daily_v WHERE day = today AND method = 'cash';
  IF after_amt - before_amt <> 7700 THEN
    RAISE EXCEPTION 't09_payment_views: finance_daily_v grew by % instead of 7700', after_amt - before_amt;
  END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t09_payment_views'; END $$;
