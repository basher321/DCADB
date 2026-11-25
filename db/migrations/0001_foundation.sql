-- DB-01 Foundation: schema dcab, helper functions, default privileges.
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

CREATE SCHEMA dcab AUTHORIZATION dcenter_migrator;
REVOKE ALL ON SCHEMA dcab FROM PUBLIC;
GRANT USAGE ON SCHEMA dcab TO dcenter_app;

-- Keeps updated_at current on every UPDATE.
CREATE FUNCTION dcab.set_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at := now();
  RETURN NEW;
END
$$;

-- Random version-4 uuid. PostgreSQL 10 on this host has no pgcrypto, so this
-- stands in for gen_random_uuid(). The backend normally supplies ids itself.
CREATE FUNCTION dcab.gen_random_uuid() RETURNS uuid
LANGUAGE sql VOLATILE AS $$
  SELECT (substr(h, 1, 8) || '-' || substr(h, 9, 4) || '-4' || substr(h, 14, 3) || '-'
          || substr('89ab', 1 + floor(random() * 4)::int, 1) || substr(h, 18, 3) || '-'
          || substr(h, 21, 12))::uuid
  FROM (SELECT md5(random()::text || clock_timestamp()::text || pg_backend_pid()::text
                   || random()::text) AS h) s
$$;

REVOKE ALL ON FUNCTION dcab.set_updated_at() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.gen_random_uuid() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION dcab.gen_random_uuid() TO dcenter_app;

-- Tables and sequences created later by dcenter_migrator in dcab.
ALTER DEFAULT PRIVILEGES FOR ROLE dcenter_migrator IN SCHEMA dcab
  GRANT SELECT, INSERT, UPDATE ON TABLES TO dcenter_app;
ALTER DEFAULT PRIVILEGES FOR ROLE dcenter_migrator IN SCHEMA dcab
  GRANT USAGE, SELECT ON SEQUENCES TO dcenter_app;
ALTER DEFAULT PRIVILEGES FOR ROLE dcenter_migrator IN SCHEMA dcab
  REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
