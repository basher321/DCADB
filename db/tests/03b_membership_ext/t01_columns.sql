-- run_as: app
-- t01: the three new tables and two views have exactly the Contract columns (names and types).
DO $$
DECLARE missing text; extra text;
  objs text[] := ARRAY['number_sequences','membership_periods','membership_change_requests',
                       'member_directory_v','member_verification_v'];
BEGIN
  CREATE TEMP TABLE t01_expected (table_name text, column_name text, data_type text) ON COMMIT DROP;
  INSERT INTO t01_expected VALUES
    ('number_sequences','id','uuid'), ('number_sequences','scope','text'),
    ('number_sequences','last_value','integer'),
    ('number_sequences','created_at','timestamp with time zone'),
    ('number_sequences','updated_at','timestamp with time zone'),
    ('membership_periods','id','uuid'), ('membership_periods','member_id','uuid'),
    ('membership_periods','category_id','uuid'), ('membership_periods','period_start','date'),
    ('membership_periods','period_end','date'), ('membership_periods','fee_poisha','bigint'),
    ('membership_periods','source','text'), ('membership_periods','status','text'),
    ('membership_periods','created_at','timestamp with time zone'),
    ('membership_periods','updated_at','timestamp with time zone'),
    ('membership_change_requests','id','uuid'), ('membership_change_requests','member_id','uuid'),
    ('membership_change_requests','from_category_id','uuid'),
    ('membership_change_requests','to_category_id','uuid'),
    ('membership_change_requests','status','text'), ('membership_change_requests','note','text'),
    ('membership_change_requests','decided_by','uuid'),
    ('membership_change_requests','decided_at','timestamp with time zone'),
    ('membership_change_requests','created_at','timestamp with time zone'),
    ('membership_change_requests','updated_at','timestamp with time zone'),
    ('member_directory_v','id','uuid'), ('member_directory_v','full_name','text'),
    ('member_directory_v','profession','text'), ('member_directory_v','organization','text'),
    ('member_directory_v','designation','text'), ('member_directory_v','city','text'),
    ('member_directory_v','division','text'), ('member_directory_v','category_name','text'),
    ('member_directory_v','photo_storage_key','text'),
    ('member_verification_v','verify_code','text'), ('member_verification_v','member_no','text'),
    ('member_verification_v','full_name','text'), ('member_verification_v','category_name','text'),
    ('member_verification_v','status','text'), ('member_verification_v','valid_until','date'),
    ('member_verification_v','is_valid','boolean');

  SELECT string_agg(table_name || '.' || column_name || ' ' || data_type, ', ') INTO missing
  FROM (SELECT * FROM t01_expected
        EXCEPT SELECT table_name::text, column_name::text, data_type::text
               FROM information_schema.columns
               WHERE table_schema = 'dcab' AND table_name = ANY (objs)) m;
  SELECT string_agg(table_name || '.' || column_name || ' ' || data_type, ', ') INTO extra
  FROM (SELECT table_name::text, column_name::text, data_type::text
        FROM information_schema.columns
        WHERE table_schema = 'dcab' AND table_name = ANY (objs)
        EXCEPT SELECT * FROM t01_expected) x;
  IF missing IS NOT NULL THEN RAISE EXCEPTION 't01_columns: missing or wrong type: %', missing; END IF;
  IF extra IS NOT NULL THEN RAISE EXCEPTION 't01_columns: unexpected: %', extra; END IF;
  DROP TABLE t01_expected;
  RAISE NOTICE 'OK t01_columns';
END
$$;
