-- run_as: app
-- t01: the six DB-03 tables have exactly the Contract columns (names and types),
--      including the columns added by DB-03b (0006).
DO $$
DECLARE missing text; extra text;
  tbls text[] := ARRAY['membership_categories','membership_applications','application_documents',
                       'members','member_id_cards','member_number_counters'];
BEGIN
  CREATE TEMP TABLE t01_expected (table_name text, column_name text, data_type text) ON COMMIT DROP;
  INSERT INTO t01_expected VALUES
    ('membership_categories','id','uuid'), ('membership_categories','code','text'),
    ('membership_categories','name','text'), ('membership_categories','description','text'),
    ('membership_categories','applicant_type','text'), ('membership_categories','fee_poisha','bigint'),
    ('membership_categories','billing_period','text'), ('membership_categories','validity_months','integer'),
    ('membership_categories','required_document_kinds','ARRAY'), ('membership_categories','is_active','boolean'),
    ('membership_categories','sort_order','integer'),
    ('membership_categories','eligibility_note','text'), ('membership_categories','benefits','jsonb'),
    ('membership_categories','has_voting_rights','boolean'), ('membership_categories','committee_eligible','boolean'),
    ('membership_categories','payment_required','boolean'),
    ('membership_categories','created_at','timestamp with time zone'),
    ('membership_categories','updated_at','timestamp with time zone'),
    ('membership_applications','id','uuid'), ('membership_applications','applicant_user_id','uuid'),
    ('membership_applications','category_id','uuid'), ('membership_applications','status','text'),
    ('membership_applications','full_name','text'), ('membership_applications','organization_name','text'),
    ('membership_applications','designation','text'), ('membership_applications','profession','text'),
    ('membership_applications','city','text'), ('membership_applications','phone','text'),
    ('membership_applications','form_data','jsonb'),
    ('membership_applications','submitted_at','timestamp with time zone'),
    ('membership_applications','reviewed_by_user_id','uuid'),
    ('membership_applications','reviewed_at','timestamp with time zone'),
    ('membership_applications','decision_note','text'),
    ('membership_applications','application_no','text'), ('membership_applications','division','text'),
    ('membership_applications','experience_years','integer'), ('membership_applications','education','text'),
    ('membership_applications','fee_poisha','bigint'), ('membership_applications','eligibility_result','text'),
    ('membership_applications','eligibility_checked_at','timestamp with time zone'),
    ('membership_applications','correction_note','text'),
    ('membership_applications','created_at','timestamp with time zone'),
    ('membership_applications','updated_at','timestamp with time zone'),
    ('application_documents','id','uuid'), ('application_documents','application_id','uuid'),
    ('application_documents','kind','text'), ('application_documents','storage_key','text'),
    ('application_documents','original_filename','text'), ('application_documents','content_type','text'),
    ('application_documents','size_bytes','integer'), ('application_documents','sha256','text'),
    ('application_documents','status','text'), ('application_documents','uploaded_by_user_id','uuid'),
    ('application_documents','reviewed_by_user_id','uuid'),
    ('application_documents','reviewed_at','timestamp with time zone'),
    ('application_documents','review_note','text'),
    ('application_documents','created_at','timestamp with time zone'),
    ('application_documents','updated_at','timestamp with time zone'),
    ('members','id','uuid'), ('members','member_no','text'), ('members','user_id','uuid'),
    ('members','category_id','uuid'), ('members','application_id','uuid'), ('members','status','text'),
    ('members','display_name','text'), ('members','organization_name','text'),
    ('members','designation','text'), ('members','profession','text'), ('members','city','text'),
    ('members','photo_storage_key','text'), ('members','joined_on','date'),
    ('members','valid_until','date'), ('members','directory_visible','boolean'),
    ('members','approved_by_user_id','uuid'), ('members','status_note','text'),
    ('members','terminated_at','timestamp with time zone'),
    ('members','division','text'), ('members','bio','text'),
    ('members','created_at','timestamp with time zone'), ('members','updated_at','timestamp with time zone'),
    ('member_id_cards','id','uuid'), ('member_id_cards','member_id','uuid'),
    ('member_id_cards','verify_code','text'), ('member_id_cards','status','text'),
    ('member_id_cards','issued_at','timestamp with time zone'), ('member_id_cards','valid_until','date'),
    ('member_id_cards','issued_by_user_id','uuid'),
    ('member_id_cards','revoked_at','timestamp with time zone'), ('member_id_cards','revoke_reason','text'),
    ('member_id_cards','created_at','timestamp with time zone'),
    ('member_id_cards','updated_at','timestamp with time zone'),
    ('member_number_counters','id','uuid'), ('member_number_counters','year','integer'),
    ('member_number_counters','last_number','integer'),
    ('member_number_counters','created_at','timestamp with time zone'),
    ('member_number_counters','updated_at','timestamp with time zone');

  SELECT string_agg(table_name || '.' || column_name || ' ' || data_type, ', ') INTO missing
  FROM (SELECT * FROM t01_expected
        EXCEPT SELECT table_name::text, column_name::text, data_type::text
               FROM information_schema.columns
               WHERE table_schema = 'dcab' AND table_name = ANY (tbls)) m;
  SELECT string_agg(table_name || '.' || column_name || ' ' || data_type, ', ') INTO extra
  FROM (SELECT table_name::text, column_name::text, data_type::text
        FROM information_schema.columns
        WHERE table_schema = 'dcab' AND table_name = ANY (tbls)
        EXCEPT SELECT * FROM t01_expected) x;
  IF missing IS NOT NULL THEN RAISE EXCEPTION 't01_columns: missing or wrong type: %', missing; END IF;
  IF extra IS NOT NULL THEN RAISE EXCEPTION 't01_columns: unexpected: %', extra; END IF;
  DROP TABLE t01_expected;
  RAISE NOTICE 'OK t01_columns';
END
$$;
