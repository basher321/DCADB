-- run_as: app
-- t04: users.updated_at changes on UPDATE; created_at does not.
BEGIN;
DO $$
DECLARE uid uuid; c timestamptz; u timestamptz;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash, created_at, updated_at)
  VALUES ('t04@x.com', 'Time Test', '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g',
          '2000-01-01', '2000-01-01')
  RETURNING id INTO uid;
  UPDATE dcab.users SET full_name = 'Time Test Two' WHERE id = uid;
  SELECT created_at, updated_at INTO c, u FROM dcab.users WHERE id = uid;
  IF u = '2000-01-01'::timestamptz THEN RAISE EXCEPTION 't04_updated_at: updated_at did not change'; END IF;
  IF c <> '2000-01-01'::timestamptz THEN RAISE EXCEPTION 't04_updated_at: created_at changed'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t04_updated_at'; END $$;
