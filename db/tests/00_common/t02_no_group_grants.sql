-- run_as: app
-- 00_common/t02: tables and sequences in dcab and dcab_meta grant privileges only to
-- dcenter_migrator (owner) and dcenter_app; no cPanel group role (named like the database).
DO $$
DECLARE bad text;
BEGIN
  SELECT string_agg(DISTINCT c.oid::regclass::text || ' -> ' || pg_get_userbyid(a.grantee) || ' ' || a.privilege_type, ', ')
    INTO bad
  FROM pg_class c
  CROSS JOIN LATERAL aclexplode(c.relacl) a
  WHERE c.relnamespace IN ('dcab'::regnamespace, 'dcab_meta'::regnamespace)
    AND c.relkind IN ('r', 'S', 'v', 'm')
    AND a.grantee <> c.relowner
    AND pg_get_userbyid(a.grantee) <> 'dcenter_app';
  IF bad IS NOT NULL THEN RAISE EXCEPTION 't02_no_group_grants: unexpected grants: %', bad; END IF;
  RAISE NOTICE 'OK t02_no_group_grants';
END
$$;
