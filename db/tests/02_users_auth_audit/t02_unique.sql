-- run_as: app
-- t02: emails differing only in case collide (unique_violation); so does a shared phone.
BEGIN;
DO $$
DECLARE h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g'; ok boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash, phone)
  VALUES ('Tahmina@X.com', 'Tahmina Akter', h, '+8801712345678');

  ok := false;
  BEGIN
    INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('tahmina@x.com', 'Second Person', h);
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't02_unique: email differing only in case was accepted'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.users (email, full_name, password_hash, phone)
    VALUES ('other@x.com', 'Other Person', h, '+8801712345678');
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't02_unique: duplicate phone was accepted'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t02_unique'; END $$;
