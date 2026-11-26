-- DB-03c follow-up (specs/db/03c_owner_guards.md): row-level guards from 0007
-- fire only when a row matches, so a non-owner DELETE of no rows still
-- succeeded. Replace each _guard_owner_only with a statement-level trigger,
-- which fires for every DELETE/UPDATE/INSERT statement, matching rows or not.
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT g.tgrelid::regclass::text AS tbl, c.relname
           FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid
           WHERE g.tgname = '_guard_owner_only' AND NOT g.tgisinternal
           ORDER BY 1 LOOP
    EXECUTE format('DROP TRIGGER _guard_owner_only ON %s', r.tbl);
    EXECUTE format('CREATE TRIGGER _guard_owner_only BEFORE %s ON %s '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()',
                   CASE WHEN r.tbl = 'dcab_meta.schema_migrations' THEN 'INSERT OR UPDATE OR DELETE'
                        WHEN r.relname = 'audit_logs' THEN 'UPDATE OR DELETE'
                        ELSE 'DELETE' END,
                   r.tbl);
  END LOOP;
END
$$;
