-- run_as: app
-- t08: leadership_v shows only the active central committee's active people, in serial order.
--      Any existing active central committee is set aside first (inside this transaction).
BEGIN;
DO $$
DECLARE central uuid; sub uuid; got text;
BEGIN
  UPDATE dcab.committees SET is_active = false WHERE kind = 'central' AND is_active;
  INSERT INTO dcab.committees (slug, name, kind) VALUES ('t08-central', 'Test Central Committee', 'central') RETURNING id INTO central;
  INSERT INTO dcab.committees (slug, name, kind) VALUES ('t08-sub', 'Test Sub Committee', 'sub') RETURNING id INTO sub;
  INSERT INTO dcab.committee_members (committee_id, full_name, position) VALUES
    (central, 'Treasurer T', 'treasurer'), (central, 'President P', 'founder_president'),
    (central, 'Secretary S', 'general_secretary'), (sub, 'Sub Convener', 'convener');
  INSERT INTO dcab.committee_members (committee_id, full_name, position, status, left_on)
  VALUES (central, 'Former F', 'director', 'former', current_date);

  SELECT string_agg(position_label || ':' || full_name, '|') INTO got
  FROM (SELECT position_label, full_name FROM dcab.leadership_v) s;
  IF got IS DISTINCT FROM 'Founder & President:President P|General Secretary:Secretary S|Treasurer:Treasurer T' THEN
    RAISE EXCEPTION 't08_leadership: got %', got;
  END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t08_leadership'; END $$;
