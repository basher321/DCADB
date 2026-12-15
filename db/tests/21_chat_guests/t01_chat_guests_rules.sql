-- run_as: app
-- t01 (DB-25, migration 0034): chat_guests keeps its rules for the app role: a Bangladesh mobile number,
--     one row per user, and the app can neither DELETE nor TRUNCATE.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  u uuid; failed boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t01guest@guest.invalid', 'Guest One', h) RETURNING id INTO u;
  INSERT INTO dcab.chat_guests (user_id, phone, ip) VALUES (u, '+8801712345678', '127.0.0.1');

  failed := false;
  BEGIN
    INSERT INTO dcab.chat_guests (user_id, phone) VALUES (u, '+8801812345678');
  EXCEPTION WHEN unique_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_guests_rules: two guest rows for one user'; END IF;

  failed := false;
  BEGIN
    UPDATE dcab.chat_guests SET phone = '01712345678' WHERE user_id = u;
  EXCEPTION WHEN check_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_guests_rules: a phone without +880 was accepted'; END IF;

  failed := false;
  BEGIN
    DELETE FROM dcab.chat_guests WHERE user_id = u;
  EXCEPTION WHEN insufficient_privilege OR restrict_violation OR raise_exception THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_guests_rules: the app deleted a guest row'; END IF;

  failed := false;
  BEGIN
    TRUNCATE dcab.chat_guests;
  EXCEPTION WHEN insufficient_privilege OR restrict_violation OR raise_exception OR feature_not_supported THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_guests_rules: the app truncated chat_guests'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t01_chat_guests_rules'; END $$;
