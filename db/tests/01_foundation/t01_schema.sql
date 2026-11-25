-- run_as: app
-- t01: schema dcab exists, owned by dcenter_migrator; app has USAGE, not CREATE.
DO $$
DECLARE owner text;
BEGIN
  SELECT pg_get_userbyid(nspowner) INTO owner FROM pg_namespace WHERE nspname = 'dcab';
  IF owner IS NULL THEN RAISE EXCEPTION 't01_schema: schema dcab missing'; END IF;
  IF owner <> 'dcenter_migrator' THEN RAISE EXCEPTION 't01_schema: dcab owned by %', owner; END IF;
  IF NOT has_schema_privilege('dcab', 'USAGE') THEN RAISE EXCEPTION 't01_schema: app lacks USAGE'; END IF;
  IF has_schema_privilege('dcab', 'CREATE') THEN RAISE EXCEPTION 't01_schema: app has CREATE'; END IF;
  RAISE NOTICE 'OK t01_schema';
END
$$;
