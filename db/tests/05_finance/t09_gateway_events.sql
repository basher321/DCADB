-- run_as: app
-- t09: a gateway message is stored once; it can be processed once; the message never changes.
BEGIN;
DO $$
DECLARE ev uuid; ok boolean; s text;
BEGIN
  INSERT INTO dcab.gateway_events (kind, tran_id, payload, payload_sha256)
  VALUES ('ipn', 'DCAB-TX-0009', '{"status": "VALID"}', repeat('a', 64)) RETURNING id INTO ev;

  ok := false;
  BEGIN
    INSERT INTO dcab.gateway_events (kind, tran_id, payload, payload_sha256)
    VALUES ('ipn', 'DCAB-TX-0009', '{"status": "VALID"}', repeat('a', 64));
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't09_gateway_events: duplicate message stored'; END IF;

  ok := false;
  BEGIN
    UPDATE dcab.gateway_events SET payload = '{"status": "FAILED"}' WHERE id = ev;
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'gateway_events is append-only' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't09_gateway_events: payload changed'; END IF;

  UPDATE dcab.gateway_events SET result = 'duplicate', processed_at = now(), note = 'already applied' WHERE id = ev;

  ok := false;
  BEGIN
    UPDATE dcab.gateway_events SET result = 'applied' WHERE id = ev;
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'gateway_events is append-only' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't09_gateway_events: processed twice'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.gateway_events (kind, payload, payload_sha256) VALUES ('ipn', '[]', repeat('b', 64));
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't09_gateway_events: non-object payload accepted'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t09_gateway_events'; END $$;
