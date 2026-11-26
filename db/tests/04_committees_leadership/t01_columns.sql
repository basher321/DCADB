-- run_as: app
-- t01: committees, committee_members and committee_public_v have exactly the Contract columns.
DO $$
DECLARE missing text; extra text;
  objs text[] := ARRAY['committees','committee_members','committee_public_v'];
BEGIN
  CREATE TEMP TABLE t01_expected (table_name text, column_name text, data_type text) ON COMMIT DROP;
  INSERT INTO t01_expected VALUES
    ('committees','id','uuid'), ('committees','slug','text'), ('committees','name','text'),
    ('committees','kind','text'), ('committees','division','text'), ('committees','description','text'),
    ('committees','term_start','date'), ('committees','term_end','date'), ('committees','is_active','boolean'),
    ('committees','display_order','integer'), ('committees','created_by','uuid'), ('committees','updated_by','uuid'),
    ('committees','created_at','timestamp with time zone'), ('committees','updated_at','timestamp with time zone'),
    ('committee_members','id','uuid'), ('committee_members','committee_id','uuid'),
    ('committee_members','member_id','uuid'), ('committee_members','full_name','text'),
    ('committee_members','position','text'), ('committee_members','position_order','integer'),
    ('committee_members','designation','text'), ('committee_members','bio','text'),
    ('committee_members','photo_storage_key','text'), ('committee_members','public_email','text'),
    ('committee_members','public_phone','text'), ('committee_members','status','text'),
    ('committee_members','joined_on','date'), ('committee_members','left_on','date'),
    ('committee_members','created_by','uuid'), ('committee_members','updated_by','uuid'),
    ('committee_members','created_at','timestamp with time zone'),
    ('committee_members','updated_at','timestamp with time zone'),
    ('committee_public_v','committee_slug','text'), ('committee_public_v','committee_name','text'),
    ('committee_public_v','committee_kind','text'), ('committee_public_v','division','text'),
    ('committee_public_v','committee_order','integer'), ('committee_public_v','person_id','uuid'),
    ('committee_public_v','full_name','text'), ('committee_public_v','position','text'),
    ('committee_public_v','position_label','text'), ('committee_public_v','position_rank','integer'),
    ('committee_public_v','position_order','integer'), ('committee_public_v','designation','text'),
    ('committee_public_v','bio','text'), ('committee_public_v','photo_storage_key','text'),
    ('committee_public_v','public_email','text'), ('committee_public_v','public_phone','text');

  SELECT string_agg(table_name || '.' || column_name || ' ' || data_type, ', ') INTO missing
  FROM (SELECT * FROM t01_expected
        EXCEPT SELECT table_name::text, column_name::text, data_type::text FROM information_schema.columns
               WHERE table_schema = 'dcab' AND table_name = ANY (objs)) m;
  SELECT string_agg(table_name || '.' || column_name || ' ' || data_type, ', ') INTO extra
  FROM (SELECT table_name::text, column_name::text, data_type::text FROM information_schema.columns
        WHERE table_schema = 'dcab' AND table_name = ANY (objs)
        EXCEPT SELECT * FROM t01_expected) x;
  IF missing IS NOT NULL THEN RAISE EXCEPTION 't01_columns: missing or wrong type: %', missing; END IF;
  IF extra IS NOT NULL THEN RAISE EXCEPTION 't01_columns: unexpected: %', extra; END IF;
  DROP TABLE t01_expected;
  RAISE NOTICE 'OK t01_columns';
END
$$;
