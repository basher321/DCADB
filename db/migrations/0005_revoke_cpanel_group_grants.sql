-- DB-03 host fix (specs/db/03_membership.md, Host adaptations): cPanel grants
-- ALL on existing tables to a group role named like the database
-- (dcenter_staging, dcenter_dcab), and dcenter_app is a member of that role,
-- so the app could DELETE/TRUNCATE users and write the migration ledger,
-- breaking DB-01 and DB-02 rules. Remove those grants from schema dcab and
-- dcab_meta. 00_common/t02 fails if cPanel adds them again.
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = current_database()) THEN
    EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA dcab FROM %I', current_database());
    EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA dcab FROM %I', current_database());
    EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA dcab_meta FROM %I', current_database());
    EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA dcab_meta FROM %I', current_database());
  END IF;
END
$$;
