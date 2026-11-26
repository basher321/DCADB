-- run_as: app
-- t06: membership_periods rules: end after start, NULL end exactly for one_time categories,
--      source list, one period per member and start date.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  ins text := 'INSERT INTO dcab.membership_periods (member_id, category_id, period_start, period_end, fee_poisha, source)'
              ' VALUES (%L, %L, %L, %L, 100000, %L)';
  uid uuid; yearly uuid; life uuid; mem uuid; ok boolean; s text;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t06x@x.com', 'Period Person', h) RETURNING id INTO uid;
  SELECT id INTO yearly FROM dcab.membership_categories WHERE code = 'general';
  SELECT id INTO life FROM dcab.membership_categories WHERE code = 'life';
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name)
  VALUES ('DCAB-2099-0001', uid, yearly, 'Period Person') RETURNING id INTO mem;
  EXECUTE format(ins, mem, yearly, '2027-01-01', '2027-12-31', 'renewal');

  FOREACH s IN ARRAY ARRAY[
    format(ins, mem, yearly, '2028-01-01', '2027-12-31', 'renewal'),
    format(ins, mem, yearly, '2028-01-01', NULL, 'renewal'),
    format(ins, mem, life, '2028-01-01', '2028-12-31', 'upgrade'),
    format(ins, mem, yearly, '2028-01-01', '2028-12-31', 'gift')] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't06_periods: accepted: %', s; END IF;
  END LOOP;

  ok := false;
  BEGIN
    EXECUTE format(ins, mem, yearly, '2027-01-01', '2027-06-30', 'renewal');
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't06_periods: duplicate period_start accepted'; END IF;

  -- life period with no end is accepted
  EXECUTE format(ins, mem, life, '2028-01-01', NULL, 'upgrade');
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t06_periods'; END $$;
