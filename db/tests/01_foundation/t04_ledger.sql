-- run_as: app
-- t04: the ledger lists 0001_foundation.sql with a sha256 checksum.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM dcab_meta.schema_migrations
                 WHERE filename = '0001_foundation.sql' AND checksum ~ '^[0-9a-f]{64}$') THEN
    RAISE EXCEPTION 't04_ledger: 0001_foundation.sql not recorded with a sha256 checksum';
  END IF;
  RAISE NOTICE 'OK t04_ledger';
END
$$;
