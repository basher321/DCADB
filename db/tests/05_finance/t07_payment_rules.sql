-- run_as: app
-- t07: manual payments need a transaction ID, a verifier to post, and an ID is used once
--      (any letter case) unless the first was rejected; gateway payments need tran_id, a
--      val_id to post, and a unique tran_id.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; inv uuid; inv2 uuid; p1 uuid; ok boolean; s text;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('f07@x.com', 'Rule Payer', h) RETURNING id INTO uid;
  INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (uid, 'donation', 'One', 1000) RETURNING id INTO inv;
  INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha) VALUES (uid, 'donation', 'Two', 1000) RETURNING id INTO inv2;
  INSERT INTO dcab.payments (invoice_id, method, amount_poisha, external_txn_id) VALUES (inv, 'bkash_manual', 1000, 'ABC12345') RETURNING id INTO p1;
  INSERT INTO dcab.payments (invoice_id, method, amount_poisha, sslcz_tran_id) VALUES (inv2, 'sslcommerz', 1000, 'DCAB-TX-0001');

  FOREACH s IN ARRAY ARRAY[
    format('INSERT INTO dcab.payments (invoice_id, method, amount_poisha) VALUES (%L, ''bkash_manual'', 1000)', inv),
    format('UPDATE dcab.payments SET status = ''posted'', posted_at = now() WHERE id = %L', p1),
    format('INSERT INTO dcab.payments (invoice_id, method, amount_poisha) VALUES (%L, ''sslcommerz'', 1000)', inv2),
    format('UPDATE dcab.payments SET status = ''posted'', posted_at = now() WHERE sslcz_tran_id = ''DCAB-TX-0001''')] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't07_payment_rules: accepted: %', s; END IF;
  END LOOP;

  FOREACH s IN ARRAY ARRAY[
    format('INSERT INTO dcab.payments (invoice_id, method, amount_poisha, external_txn_id) VALUES (%L, ''bkash_manual'', 1000, ''abc12345'')', inv2),
    format('INSERT INTO dcab.payments (invoice_id, method, amount_poisha, sslcz_tran_id) VALUES (%L, ''sslcommerz'', 1000, ''DCAB-TX-0001'')', inv)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN unique_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't07_payment_rules: duplicate accepted: %', s; END IF;
  END LOOP;

  -- after the first is rejected, the same ID may be submitted again
  UPDATE dcab.payments SET status = 'rejected', failure_reason = 'Amount did not match' WHERE id = p1;
  INSERT INTO dcab.payments (invoice_id, method, amount_poisha, external_txn_id) VALUES (inv, 'bkash_manual', 1000, 'ABC12345');
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t07_payment_rules'; END $$;
