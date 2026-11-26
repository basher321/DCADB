-- run_as: app
-- t07: updated_at changes on UPDATE of committees and committee_members; created_at does not.
BEGIN;
DO $$
DECLARE old timestamptz := '2000-01-01'; com uuid; p uuid; c timestamptz; u timestamptz;
BEGIN
  INSERT INTO dcab.committees (slug, name, kind, created_at, updated_at)
  VALUES ('t07-sub', 'Time Committee', 'sub', old, old) RETURNING id INTO com;
  INSERT INTO dcab.committee_members (committee_id, full_name, position, created_at, updated_at)
  VALUES (com, 'Time Person', 'member', old, old) RETURNING id INTO p;
  UPDATE dcab.committees SET display_order = 5 WHERE id = com;
  UPDATE dcab.committee_members SET position_order = 5 WHERE id = p;

  SELECT created_at, updated_at INTO c, u FROM dcab.committees WHERE id = com;
  IF u = old OR c <> old THEN RAISE EXCEPTION 't07_updated_at: committees timestamps wrong'; END IF;
  SELECT created_at, updated_at INTO c, u FROM dcab.committee_members WHERE id = p;
  IF u = old OR c <> old THEN RAISE EXCEPTION 't07_updated_at: committee_members timestamps wrong'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t07_updated_at'; END $$;
