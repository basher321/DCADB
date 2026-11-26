-- run_as: app
-- t08: member_directory_v shows active listed members only and has no private columns.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  cat uuid; u uuid; shown uuid; susp uuid; hidden uuid; n int; leaked text;
BEGIN
  SELECT id INTO cat FROM dcab.membership_categories WHERE code = 'professional';
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t08a@x.com', 'Shown Member', h) RETURNING id INTO u;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name, directory_visible)
  VALUES ('DCAB-2099-0001', u, cat, 'Shown Member', true) RETURNING id INTO shown;
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t08b@x.com', 'Suspended Member', h) RETURNING id INTO u;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name, directory_visible, status)
  VALUES ('DCAB-2099-0002', u, cat, 'Suspended Member', true, 'suspended') RETURNING id INTO susp;
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t08c@x.com', 'Hidden Member', h) RETURNING id INTO u;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name, directory_visible)
  VALUES ('DCAB-2099-0003', u, cat, 'Hidden Member', false) RETURNING id INTO hidden;

  SELECT count(*) INTO n FROM dcab.member_directory_v WHERE id = shown AND category_name = 'Professional';
  IF n <> 1 THEN RAISE EXCEPTION 't08_directory_view: active listed member missing'; END IF;
  SELECT count(*) INTO n FROM dcab.member_directory_v WHERE id IN (susp, hidden);
  IF n <> 0 THEN RAISE EXCEPTION 't08_directory_view: suspended or hidden member shown'; END IF;

  SELECT string_agg(column_name::text, ', ') INTO leaked
  FROM information_schema.columns
  WHERE table_schema = 'dcab' AND table_name = 'member_directory_v'
    AND column_name IN ('member_no', 'verify_code', 'email', 'phone', 'bio', 'user_id');
  IF leaked IS NOT NULL THEN RAISE EXCEPTION 't08_directory_view: exposes %', leaked; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t08_directory_view'; END $$;
