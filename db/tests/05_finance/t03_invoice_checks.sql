-- run_as: app
-- t03: invoice CHECKs, invoice number format, and a new invoice must start open.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  y text := to_char(now() AT TIME ZONE 'Asia/Dhaka', 'YYYY');
  uid uuid; inv uuid; no text; ok boolean; s text;
  ins text := 'INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (%L, %L, ''Test fee'', %s)';
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('f03@x.com', 'Invoice Person', h) RETURNING id INTO uid;
  INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha)
  VALUES (uid, 'donation', 'Donation', 50000) RETURNING id, invoice_no INTO inv, no;
  IF no !~ ('^INV-' || y || '-[0-9]{5}$') THEN RAISE EXCEPTION 't03_invoice_checks: bad invoice_no %', no; END IF;

  FOREACH s IN ARRAY ARRAY[
    format(ins, uid, 'application_fee', 100),
    format(ins, uid, 'membership_fee', 100),
    format(ins, uid, 'renewal_fee', 100),
    format(ins, uid, 'upgrade_fee', 100),
    format(ins, uid, 'donation', 0),
    format(ins, uid, 'gift', 100),
    format('UPDATE dcab.invoices SET invoice_no = ''INV-26-1'' WHERE id = %L', inv),
    format('UPDATE dcab.invoices SET status = ''cancelled'' WHERE id = %L', inv)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't03_invoice_checks: accepted: %', s; END IF;
  END LOOP;

  ok := false;
  BEGIN
    INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha, status, paid_at)
    VALUES (uid, 'donation', 'Paid at birth', 100, 'paid', now());
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'invoice is paid only by a posted payment' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't03_invoice_checks: invoice inserted as paid'; END IF;

  UPDATE dcab.invoices SET status = 'cancelled', cancelled_at = now(), cancel_reason = 'Test' WHERE id = inv;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t03_invoice_checks'; END $$;
