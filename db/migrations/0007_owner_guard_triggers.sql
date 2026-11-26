-- DB-03c Owner guard triggers (specs/db/03c_owner_guards.md).
-- cPanel keeps granting ALL on existing tables to the group role named like
-- the database, and dcenter_app is a member of it, so revoking (0005) does not
-- last. These triggers enforce the DB-01..DB-03 rules whatever is granted:
-- only the table owner (dcenter_migrator) may TRUNCATE any dcab table, DELETE
-- from tables where the app has no DELETE by spec, UPDATE audit_logs, or write
-- the migration ledger. Trigger names start with "_" so they fire first
-- (triggers fire in name order) and raise insufficient_privilege.
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

CREATE FUNCTION dcab.guard_owner_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF current_user <> (SELECT pg_get_userbyid(c.relowner) FROM pg_class c WHERE c.oid = TG_RELID) THEN
    RAISE EXCEPTION '% on %.% is reserved for the owner role', TG_OP, TG_TABLE_SCHEMA, TG_TABLE_NAME
      USING ERRCODE = 'insufficient_privilege';
  END IF;
  IF TG_LEVEL = 'STATEMENT' THEN RETURN NULL; END IF;
  IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
  RETURN NEW;
END
$$;
REVOKE ALL ON FUNCTION dcab.guard_owner_only() FROM PUBLIC;

DO $$
DECLARE t text;
BEGIN
  FOR t IN SELECT c.relname FROM pg_class c
           WHERE c.relnamespace = 'dcab'::regnamespace AND c.relkind = 'r' ORDER BY 1 LOOP
    EXECUTE format('CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
    -- The app may DELETE only from these three tables (DB-02, DB-03 specs).
    IF t NOT IN ('user_sessions', 'auth_tokens', 'application_documents') THEN
      EXECUTE format('CREATE TRIGGER _guard_owner_only BEFORE %s ON dcab.%I '
                     'FOR EACH ROW EXECUTE PROCEDURE dcab.guard_owner_only()',
                     CASE WHEN t = 'audit_logs' THEN 'UPDATE OR DELETE' ELSE 'DELETE' END, t);
    END IF;
  END LOOP;
END
$$;

-- The ledger is written only by db/migrate.sh, which connects as the owner.
CREATE TRIGGER _guard_owner_only BEFORE INSERT OR UPDATE OR DELETE ON dcab_meta.schema_migrations
  FOR EACH ROW EXECUTE PROCEDURE dcab.guard_owner_only();
CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab_meta.schema_migrations
  FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only();
