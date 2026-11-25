-- run_as: app
-- t01: the four tables have exactly the Contract columns (names and types), no more, no less.
DO $$
DECLARE missing text; extra text;
BEGIN
  CREATE TEMP TABLE t01_expected (table_name text, column_name text, data_type text) ON COMMIT DROP;
  INSERT INTO t01_expected VALUES
    ('users','id','uuid'), ('users','email','text'), ('users','phone','text'),
    ('users','full_name','text'), ('users','password_hash','text'), ('users','role','text'),
    ('users','status','text'), ('users','email_verified_at','timestamp with time zone'),
    ('users','last_login_at','timestamp with time zone'), ('users','failed_login_count','integer'),
    ('users','locked_until','timestamp with time zone'),
    ('users','password_changed_at','timestamp with time zone'),
    ('users','archived_at','timestamp with time zone'),
    ('users','created_at','timestamp with time zone'), ('users','updated_at','timestamp with time zone'),
    ('user_sessions','id','uuid'), ('user_sessions','user_id','uuid'),
    ('user_sessions','token_hash','text'), ('user_sessions','expires_at','timestamp with time zone'),
    ('user_sessions','last_seen_at','timestamp with time zone'),
    ('user_sessions','revoked_at','timestamp with time zone'), ('user_sessions','ip','inet'),
    ('user_sessions','user_agent','text'), ('user_sessions','created_at','timestamp with time zone'),
    ('user_sessions','updated_at','timestamp with time zone'),
    ('auth_tokens','id','uuid'), ('auth_tokens','user_id','uuid'), ('auth_tokens','purpose','text'),
    ('auth_tokens','token_hash','text'), ('auth_tokens','expires_at','timestamp with time zone'),
    ('auth_tokens','used_at','timestamp with time zone'),
    ('auth_tokens','created_at','timestamp with time zone'),
    ('audit_logs','id','uuid'), ('audit_logs','occurred_at','timestamp with time zone'),
    ('audit_logs','actor_user_id','uuid'), ('audit_logs','actor_role','text'),
    ('audit_logs','action','text'), ('audit_logs','entity_type','text'),
    ('audit_logs','entity_id','uuid'), ('audit_logs','summary','text'),
    ('audit_logs','details','jsonb'), ('audit_logs','ip','inet'),
    ('audit_logs','created_at','timestamp with time zone');

  SELECT string_agg(table_name || '.' || column_name || ' ' || data_type, ', ') INTO missing
  FROM (SELECT * FROM t01_expected
        EXCEPT SELECT table_name::text, column_name::text, data_type::text
               FROM information_schema.columns
               WHERE table_schema = 'dcab' AND table_name IN ('users','user_sessions','auth_tokens','audit_logs')) m;
  SELECT string_agg(table_name || '.' || column_name || ' ' || data_type, ', ') INTO extra
  FROM (SELECT table_name::text, column_name::text, data_type::text
        FROM information_schema.columns
        WHERE table_schema = 'dcab' AND table_name IN ('users','user_sessions','auth_tokens','audit_logs')
        EXCEPT SELECT * FROM t01_expected) x;
  IF missing IS NOT NULL THEN RAISE EXCEPTION 't01_columns: missing or wrong type: %', missing; END IF;
  IF extra IS NOT NULL THEN RAISE EXCEPTION 't01_columns: unexpected: %', extra; END IF;
  DROP TABLE t01_expected;
  RAISE NOTICE 'OK t01_columns';
END
$$;
