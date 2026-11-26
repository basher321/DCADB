-- run_as: app
-- t05: committee_public_v hides former people and inactive committees, and has no private columns.
BEGIN;
DO $$
DECLARE live uuid; old uuid; n int; leaked text;
BEGIN
  INSERT INTO dcab.committees (slug, name, kind) VALUES ('t05-live', 'Live Committee', 'sub') RETURNING id INTO live;
  INSERT INTO dcab.committees (slug, name, kind, is_active) VALUES ('t05-old', 'Old Committee', 'sub', false) RETURNING id INTO old;
  INSERT INTO dcab.committee_members (committee_id, full_name, position) VALUES (live, 'Current Person', 'member');
  INSERT INTO dcab.committee_members (committee_id, full_name, position, status, left_on)
  VALUES (live, 'Former Person', 'member', 'former', '2026-01-01');
  INSERT INTO dcab.committee_members (committee_id, full_name, position) VALUES (old, 'Old Person', 'member');

  SELECT count(*) INTO n FROM dcab.committee_public_v WHERE full_name = 'Current Person';
  IF n <> 1 THEN RAISE EXCEPTION 't05_view_hides: current person missing'; END IF;
  SELECT count(*) INTO n FROM dcab.committee_public_v WHERE full_name IN ('Former Person', 'Old Person');
  IF n <> 0 THEN RAISE EXCEPTION 't05_view_hides: former person or inactive committee shown'; END IF;

  SELECT string_agg(column_name::text, ', ') INTO leaked FROM information_schema.columns
  WHERE table_schema = 'dcab' AND table_name = 'committee_public_v'
    AND column_name IN ('member_id', 'created_by', 'updated_by', 'user_id');
  IF leaked IS NOT NULL THEN RAISE EXCEPTION 't05_view_hides: exposes %', leaked; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t05_view_hides'; END $$;
