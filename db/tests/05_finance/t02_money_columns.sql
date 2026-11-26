-- run_as: app
-- t02: every *_poisha column in dcab is bigint, and dcab has no numeric, real, double or money column.
DO $$
DECLARE bad text;
BEGIN
  SELECT string_agg(table_name || '.' || column_name || ' ' || data_type, ', ') INTO bad
  FROM information_schema.columns
  WHERE table_schema = 'dcab'
    AND ((column_name LIKE '%\_poisha' AND data_type <> 'bigint')
         OR data_type IN ('numeric', 'real', 'double precision', 'money'));
  IF bad IS NOT NULL THEN RAISE EXCEPTION 't02_money_columns: bad money columns: %', bad; END IF;
  RAISE NOTICE 'OK t02_money_columns';
END
$$;
