-- run_as: app
-- 00_common/t02: every table in dcab has the owner guards of 0007 (cPanel re-grants table
-- rights to its group role, so these triggers, not grants, keep the rules):
--   all tables: _guard_truncate (BEFORE TRUNCATE, statement);
--   all except user_sessions, auth_tokens, application_documents: _guard_owner_only
--   BEFORE DELETE, statement level (audit_logs: UPDATE and DELETE);
--   dcab_meta.schema_migrations: both, covering INSERT, UPDATE, DELETE.
-- A new table without its guards fails here: add the triggers in the table's migration.
DO $$
DECLARE missing text;
BEGIN
  WITH tbl AS (
    SELECT c.oid, c.oid::regclass::text AS name, c.relname
    FROM pg_class c
    WHERE c.relkind = 'r'
      AND (c.relnamespace = 'dcab'::regnamespace
           OR c.oid = 'dcab_meta.schema_migrations'::regclass)),
  need AS (
    SELECT oid, name, '_guard_truncate' AS tg, 2 | 32 AS bits, false AS row_level FROM tbl
    UNION ALL
    SELECT oid, name, '_guard_owner_only',
           2 | CASE WHEN name = 'dcab_meta.schema_migrations' THEN 4 | 8 | 16
                    WHEN relname = 'audit_logs' THEN 8 | 16
                    ELSE 8 END, false
    FROM tbl WHERE relname NOT IN ('user_sessions', 'auth_tokens', 'application_documents'))
  SELECT string_agg(n.name || '.' || n.tg, ', ') INTO missing
  FROM need n
  WHERE NOT EXISTS (
    SELECT 1 FROM pg_trigger g
    WHERE g.tgrelid = n.oid AND g.tgname = n.tg AND g.tgenabled <> 'D'
      AND g.tgfoid = 'dcab.guard_owner_only()'::regprocedure
      AND (g.tgtype & n.bits) = n.bits
      AND ((g.tgtype & 1) = 1) = n.row_level);
  IF missing IS NOT NULL THEN RAISE EXCEPTION 't02_guard_triggers: missing or wrong: %', missing; END IF;
  RAISE NOTICE 'OK t02_guard_triggers';
END
$$;
