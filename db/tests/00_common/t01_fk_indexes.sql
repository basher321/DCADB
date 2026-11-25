-- run_as: app
-- 00_common/t01: every foreign key column in schema dcab is the first column of a (non-partial) index.
DO $$
DECLARE missing text;
BEGIN
  SELECT string_agg(c.conrelid::regclass::text || '.' || a.attname, ', ') INTO missing
  FROM pg_constraint c
  JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
  WHERE c.contype = 'f'
    AND c.connamespace = 'dcab'::regnamespace
    AND NOT EXISTS (SELECT 1 FROM pg_index i
                    WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1] AND i.indpred IS NULL);
  IF missing IS NOT NULL THEN RAISE EXCEPTION 't01_fk_indexes: foreign keys without an index: %', missing; END IF;
  RAISE NOTICE 'OK t01_fk_indexes';
END
$$;
