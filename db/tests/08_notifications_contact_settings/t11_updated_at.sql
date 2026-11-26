-- run_as: app
-- t11: updated_at changes on UPDATE of site_settings, notifications, outbound_messages and
--      contact_messages; created_at does not.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  old timestamptz := '2000-01-01'; uid uuid; s uuid; n uuid; o uuid; c uuid; r record; ca timestamptz; ua timestamptz;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('n11@x.com', 'Time Person', h) RETURNING id INTO uid;
  INSERT INTO dcab.site_settings (key, value, created_at, updated_at) VALUES ('test.time', '1', old, old) RETURNING id INTO s;
  INSERT INTO dcab.notifications (user_id, kind, title, created_at, updated_at) VALUES (uid, 'system', 'Hi', old, old) RETURNING id INTO n;
  INSERT INTO dcab.outbound_messages (channel, to_address, subject, body, created_at, updated_at)
  VALUES ('email', 'n11@x.com', 'Hi', 'Body', old, old) RETURNING id INTO o;
  INSERT INTO dcab.contact_messages (name, email, subject, message, created_at, updated_at)
  VALUES ('Time Visitor', 'v@x.com', 'Hi', 'Hello', old, old) RETURNING id INTO c;

  UPDATE dcab.site_settings SET value = '2' WHERE id = s;
  UPDATE dcab.notifications SET read_at = now() WHERE id = n;
  UPDATE dcab.outbound_messages SET status = 'sending', attempts = 1 WHERE id = o;
  UPDATE dcab.contact_messages SET status = 'in_progress' WHERE id = c;

  FOR r IN SELECT * FROM (VALUES ('site_settings', s), ('notifications', n), ('outbound_messages', o),
                                 ('contact_messages', c)) v (t, rid) LOOP
    EXECUTE format('SELECT created_at, updated_at FROM dcab.%I WHERE id = $1', r.t) INTO ca, ua USING r.rid;
    IF ua = old THEN RAISE EXCEPTION 't11_updated_at: %.updated_at did not change', r.t; END IF;
    IF ca <> old THEN RAISE EXCEPTION 't11_updated_at: %.created_at changed', r.t; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t11_updated_at'; END $$;
