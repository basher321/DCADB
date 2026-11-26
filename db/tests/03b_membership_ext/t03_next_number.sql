-- run_as: app
-- t03: next_number counts 1, 2; a call inside a rolled-back savepoint uses no number;
--      member: scopes and malformed scopes are rejected.
BEGIN;
DO $$
DECLARE a int; b int;
BEGIN
  a := dcab.next_number('application:2099');
  b := dcab.next_number('application:2099');
  IF a <> 1 OR b <> 2 THEN RAISE EXCEPTION 't03_next_number: expected 1, 2 got %, %', a, b; END IF;
END
$$;
SAVEPOINT t03_sp;
DO $$ BEGIN PERFORM dcab.next_number('application:2099'); END $$;
ROLLBACK TO SAVEPOINT t03_sp;
DO $$
DECLARE n int; s text; ok boolean;
BEGIN
  n := dcab.next_number('application:2099');
  IF n <> 3 THEN RAISE EXCEPTION 't03_next_number: after rolled-back call expected 3, got %', n; END IF;
  FOREACH s IN ARRAY ARRAY['member:2099', 'bad', 'application:99'] LOOP
    ok := false;
    BEGIN
      PERFORM dcab.next_number(s);
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't03_next_number: scope % accepted', s; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t03_next_number'; END $$;
