-- run_as: app
-- t06: dcab.next_member_no gives DCAB-YYYY-NNNN in sequence per year and does not truncate past 9999.
BEGIN;
DO $$
DECLARE a text; b text; c text; d text;
BEGIN
  a := dcab.next_member_no(2099);
  b := dcab.next_member_no(2099);
  c := dcab.next_member_no(2098);
  IF a <> 'DCAB-2099-0001' OR b <> 'DCAB-2099-0002' OR c <> 'DCAB-2098-0001' THEN
    RAISE EXCEPTION 't06_member_no: got %, %, %', a, b, c;
  END IF;
  UPDATE dcab.member_number_counters SET last_number = 9999 WHERE year = 2099;
  d := dcab.next_member_no(2099);
  IF d <> 'DCAB-2099-10000' THEN RAISE EXCEPTION 't06_member_no: after 9999 got %', d; END IF;
  IF d !~ '^DCAB-[0-9]{4}-[0-9]{4,}$' THEN RAISE EXCEPTION 't06_member_no: % breaks member_no format', d; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t06_member_no'; END $$;
