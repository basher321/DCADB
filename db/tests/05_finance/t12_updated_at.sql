-- run_as: app
-- t12: updated_at changes on UPDATE of invoices, payments and gateway_events; created_at does not.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  old timestamptz := '2000-01-01'; uid uuid; inv uuid; pay uuid; ev uuid; r record; c timestamptz; u timestamptz;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('f12@x.com', 'Time Payer', h) RETURNING id INTO uid;
  INSERT INTO dcab.invoices (user_id, purpose, description, total_poisha, created_at, updated_at)
  VALUES (uid, 'donation', 'Time', 100, old, old) RETURNING id INTO inv;
  INSERT INTO dcab.payments (invoice_id, method, amount_poisha, external_txn_id, created_at, updated_at)
  VALUES (inv, 'bank_manual', 100, 'BANK-REF-12', old, old) RETURNING id INTO pay;
  INSERT INTO dcab.gateway_events (kind, payload, payload_sha256, created_at, updated_at)
  VALUES ('ipn', '{}', repeat('c', 64), old, old) RETURNING id INTO ev;

  UPDATE dcab.invoices SET due_on = '2099-01-01' WHERE id = inv;
  UPDATE dcab.payments SET note = 'checked' WHERE id = pay;
  UPDATE dcab.gateway_events SET result = 'rejected', processed_at = now() WHERE id = ev;

  FOR r IN SELECT * FROM (VALUES ('invoices', inv), ('payments', pay), ('gateway_events', ev)) v (t, rid) LOOP
    EXECUTE format('SELECT created_at, updated_at FROM dcab.%I WHERE id = $1', r.t) INTO c, u USING r.rid;
    IF u = old THEN RAISE EXCEPTION 't12_updated_at: %.updated_at did not change', r.t; END IF;
    IF c <> old THEN RAISE EXCEPTION 't12_updated_at: %.created_at changed', r.t; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t12_updated_at'; END $$;
