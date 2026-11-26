-- run_as: app
-- t03: only one active central committee; an inactive (past) central committee is allowed.
BEGIN;
DO $$
DECLARE ok boolean;
BEGIN
  -- Set aside an existing active central committee (e.g. DB-09 sample data); ROLLBACK restores it.
  UPDATE dcab.committees SET is_active = false WHERE kind = 'central' AND is_active;
  INSERT INTO dcab.committees (slug, name, kind) VALUES ('t03-central-a', 'Central Committee A', 'central');
  ok := false;
  BEGIN
    INSERT INTO dcab.committees (slug, name, kind) VALUES ('t03-central-b', 'Central Committee B', 'central');
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't03_one_central: second active central committee accepted'; END IF;
  INSERT INTO dcab.committees (slug, name, kind, is_active) VALUES ('t03-central-old', 'Central Committee 2024', 'central', false);
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t03_one_central'; END $$;
