-- run_as: app
-- t05: user_sessions rejects duplicate/malformed token_hash and bad expiry; app can delete one session.
BEGIN;
DO $$
DECLARE uid uuid; sid uuid; ok boolean; n int;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash)
  VALUES ('t05@x.com', 'Session Test', '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g')
  RETURNING id INTO uid;
  INSERT INTO dcab.user_sessions (user_id, token_hash, expires_at)
  VALUES (uid, repeat('a', 64), now() + interval '7 days') RETURNING id INTO sid;

  ok := false;
  BEGIN
    INSERT INTO dcab.user_sessions (user_id, token_hash, expires_at) VALUES (uid, repeat('a', 64), now() + interval '1 day');
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't05_sessions: duplicate token_hash accepted'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.user_sessions (user_id, token_hash, expires_at) VALUES (uid, 'abc', now() + interval '1 day');
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't05_sessions: token_hash abc accepted'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.user_sessions (user_id, token_hash, expires_at) VALUES (uid, repeat('b', 64), now() - interval '1 hour');
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't05_sessions: expires_at before created_at accepted'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.user_sessions (user_id, token_hash, expires_at) VALUES (uid, repeat('c', 64), now());
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't05_sessions: expires_at equal to created_at accepted'; END IF;

  DELETE FROM dcab.user_sessions WHERE id = sid;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 1 THEN RAISE EXCEPTION 't05_sessions: app could not delete its session (% rows)', n; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t05_sessions'; END $$;
