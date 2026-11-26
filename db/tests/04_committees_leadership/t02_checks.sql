-- run_as: app
-- t02: CHECK constraints on committees and committee_members reject bad values.
BEGIN;
DO $$
DECLARE
  com uuid; p uuid; ok boolean; s text;
  ins_c text := 'INSERT INTO dcab.committees (slug, name, kind, division) VALUES (%L, ''Test Committee'', %L, %L)';
BEGIN
  INSERT INTO dcab.committees (slug, name, kind) VALUES ('t02-sub', 'Sub Committee', 'sub') RETURNING id INTO com;
  INSERT INTO dcab.committee_members (committee_id, full_name, position, joined_on)
  VALUES (com, 'Person Two', 'convener', '2026-01-01') RETURNING id INTO p;

  FOREACH s IN ARRAY ARRAY[
    format(ins_c, 't02-a', 'club', NULL),
    format(ins_c, 't02-b', 'divisional', NULL),
    format(ins_c, 't02-c', 'central', 'dhaka'),
    format(ins_c, 'Bad Slug', 'sub', NULL),
    format(ins_c, 't02-d', 'divisional', 'comilla'),
    format('INSERT INTO dcab.committee_members (committee_id, full_name, position) VALUES (%L, ''X Y'', ''chairman'')', com),
    format('UPDATE dcab.committee_members SET status = ''former'' WHERE id = %L', p),
    format('UPDATE dcab.committee_members SET public_phone = ''01712345678'' WHERE id = %L', p),
    format('UPDATE dcab.committee_members SET public_email = ''x'' WHERE id = %L', p),
    format('UPDATE dcab.committee_members SET status = ''former'', left_on = ''2025-01-01'' WHERE id = %L', p),
    format('UPDATE dcab.committee_members SET photo_storage_key = ''../p.jpg'' WHERE id = %L', p)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't02_checks: accepted: %', s; END IF;
  END LOOP;

  -- correct rows are accepted
  INSERT INTO dcab.committees (slug, name, kind, division) VALUES ('t02-dhaka', 'Dhaka Division', 'divisional', 'dhaka');
  UPDATE dcab.committee_members SET status = 'former', left_on = '2026-06-30',
         public_phone = '+8801712345678', public_email = 'p@x.com' WHERE id = p;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t02_checks'; END $$;
