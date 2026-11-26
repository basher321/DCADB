-- run_as: app
-- t01: the six tables have exactly the Contract columns; the public views expose exactly
--      their table's columns minus private ones (plus seats_left); the two small views
--      have their listed columns; invoices has the two new columns.
DO $$
DECLARE missing text; extra text; tz text := 'timestamp with time zone';
  objs text[] := ARRAY['events','event_registrations','event_attendance','training_courses',
                       'training_enrolments','certificates','certificate_verification_v','cpd_summary_v'];
BEGIN
  CREATE TEMP TABLE t01_expected (table_name text, column_name text, data_type text) ON COMMIT DROP;
  INSERT INTO t01_expected VALUES
    ('events','id','uuid'), ('events','slug','text'), ('events','title','text'), ('events','summary','text'),
    ('events','description','text'), ('events','kind','text'), ('events','audience','text'), ('events','mode','text'),
    ('events','venue_name','text'), ('events','venue_address','text'), ('events','city','text'),
    ('events','division','text'), ('events','online_url','text'), ('events','starts_at',tz), ('events','ends_at',tz),
    ('events','registration_opens_at',tz), ('events','registration_closes_at',tz), ('events','capacity','integer'),
    ('events','fee_member_poisha','bigint'), ('events','fee_public_poisha','bigint'),
    ('events','cover_storage_key','text'), ('events','is_featured','boolean'), ('events','status','text'),
    ('events','published_at',tz), ('events','cancelled_at',tz), ('events','cancel_reason','text'),
    ('events','created_by','uuid'), ('events','updated_by','uuid'), ('events','created_at',tz), ('events','updated_at',tz),
    ('event_registrations','id','uuid'), ('event_registrations','event_id','uuid'),
    ('event_registrations','user_id','uuid'), ('event_registrations','member_id','uuid'),
    ('event_registrations','guest_name','text'), ('event_registrations','guest_email','text'),
    ('event_registrations','guest_phone','text'), ('event_registrations','ticket_code','text'),
    ('event_registrations','status','text'), ('event_registrations','fee_poisha','bigint'),
    ('event_registrations','confirmed_at',tz), ('event_registrations','cancelled_at',tz),
    ('event_registrations','created_at',tz), ('event_registrations','updated_at',tz),
    ('event_attendance','id','uuid'), ('event_attendance','registration_id','uuid'),
    ('event_attendance','checked_in_at',tz), ('event_attendance','checked_in_by','uuid'),
    ('event_attendance','method','text'), ('event_attendance','created_at',tz),
    ('training_courses','id','uuid'), ('training_courses','slug','text'), ('training_courses','title','text'),
    ('training_courses','summary','text'), ('training_courses','description','text'),
    ('training_courses','cpd_points','integer'), ('training_courses','duration_text','text'),
    ('training_courses','mode','text'), ('training_courses','starts_on','date'), ('training_courses','ends_on','date'),
    ('training_courses','capacity','integer'), ('training_courses','fee_member_poisha','bigint'),
    ('training_courses','fee_public_poisha','bigint'), ('training_courses','cover_storage_key','text'),
    ('training_courses','status','text'), ('training_courses','published_at',tz),
    ('training_courses','created_by','uuid'), ('training_courses','created_at',tz), ('training_courses','updated_at',tz),
    ('training_enrolments','id','uuid'), ('training_enrolments','course_id','uuid'),
    ('training_enrolments','user_id','uuid'), ('training_enrolments','member_id','uuid'),
    ('training_enrolments','status','text'), ('training_enrolments','fee_poisha','bigint'),
    ('training_enrolments','enrolled_at',tz), ('training_enrolments','completed_at',tz),
    ('training_enrolments','cpd_points_awarded','integer'),
    ('training_enrolments','created_at',tz), ('training_enrolments','updated_at',tz),
    ('certificates','id','uuid'), ('certificates','certificate_no','text'), ('certificates','verify_code','text'),
    ('certificates','kind','text'), ('certificates','user_id','uuid'), ('certificates','member_id','uuid'),
    ('certificates','membership_period_id','uuid'), ('certificates','enrolment_id','uuid'),
    ('certificates','registration_id','uuid'), ('certificates','title','text'),
    ('certificates','recipient_name','text'), ('certificates','issued_on','date'),
    ('certificates','pdf_storage_key','text'), ('certificates','pdf_sha256','text'),
    ('certificates','status','text'), ('certificates','revoked_at',tz), ('certificates','revoke_reason','text'),
    ('certificates','created_at',tz), ('certificates','updated_at',tz),
    ('certificate_verification_v','verify_code','text'), ('certificate_verification_v','certificate_no','text'),
    ('certificate_verification_v','kind','text'), ('certificate_verification_v','title','text'),
    ('certificate_verification_v','recipient_name','text'), ('certificate_verification_v','issued_on','date'),
    ('certificate_verification_v','status','text'), ('certificate_verification_v','is_valid','boolean'),
    ('cpd_summary_v','user_id','uuid'), ('cpd_summary_v','year','integer'),
    ('cpd_summary_v','courses_completed','bigint'), ('cpd_summary_v','cpd_points','bigint');

  -- public views: their table's columns minus private ones, plus seats_left
  INSERT INTO t01_expected
  SELECT v.view_name, c.column_name::text, c.data_type::text
  FROM (VALUES ('event_public_v', 'events'), ('course_public_v', 'training_courses')) v (view_name, tbl)
  JOIN information_schema.columns c ON c.table_schema = 'dcab' AND c.table_name = v.tbl
  WHERE c.column_name NOT IN ('online_url', 'created_by', 'updated_by');
  INSERT INTO t01_expected VALUES ('event_public_v','seats_left','integer'), ('course_public_v','seats_left','integer'),
    ('invoices','event_registration_id','uuid'), ('invoices','training_enrolment_id','uuid');
  objs := objs || ARRAY['event_public_v', 'course_public_v'];

  SELECT string_agg(table_name || '.' || column_name || ' ' || data_type, ', ') INTO missing
  FROM (SELECT * FROM t01_expected
        EXCEPT SELECT table_name::text, column_name::text, data_type::text FROM information_schema.columns
               WHERE table_schema = 'dcab' AND (table_name = ANY (objs) OR table_name = 'invoices')) m;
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
