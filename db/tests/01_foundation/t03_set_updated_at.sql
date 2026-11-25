-- run_as: migrator
-- t03: dcab.set_updated_at() sets updated_at on UPDATE and leaves created_at alone.
BEGIN;
CREATE TABLE dcab.t03_probe (
  id uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  name text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TRIGGER t03_probe_updated_at BEFORE UPDATE ON dcab.t03_probe
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();
INSERT INTO dcab.t03_probe (name, created_at, updated_at) VALUES ('a', '2000-01-01', '2000-01-01');
UPDATE dcab.t03_probe SET name = 'b';
DO $$
DECLARE c timestamptz; u timestamptz;
BEGIN
  SELECT created_at, updated_at INTO c, u FROM dcab.t03_probe;
  IF u = '2000-01-01'::timestamptz THEN RAISE EXCEPTION 't03_set_updated_at: updated_at not changed'; END IF;
  IF c <> '2000-01-01'::timestamptz THEN RAISE EXCEPTION 't03_set_updated_at: created_at changed'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t03_set_updated_at'; END $$;
