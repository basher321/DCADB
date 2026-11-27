-- run_as: app
-- t01: the five tables and four views have exactly the Contract columns.
DO $$
DECLARE missing text; extra text; tz text := 'timestamp with time zone';
  objs text[] := ARRAY['site_settings','receipts','notifications','outbound_messages','contact_messages',
                       'site_settings_public_v','leadership_v','member_payments_v','finance_daily_v'];
BEGIN
  CREATE TEMP TABLE t01_expected (table_name text, column_name text, data_type text) ON COMMIT DROP;
  INSERT INTO t01_expected VALUES
    ('site_settings','id','uuid'), ('site_settings','key','text'), ('site_settings','value','jsonb'),
    ('site_settings','description','text'), ('site_settings','is_public','boolean'), ('site_settings','updated_by','uuid'),
    ('site_settings','created_at',tz), ('site_settings','updated_at',tz),
    ('receipts','id','uuid'), ('receipts','payment_id','uuid'), ('receipts','receipt_no','text'),
    ('receipts','issued_at',tz), ('receipts','pdf_storage_key','text'), ('receipts','pdf_sha256','text'),
    ('receipts','created_at',tz), ('receipts','updated_at',tz),
    ('notifications','id','uuid'), ('notifications','user_id','uuid'), ('notifications','kind','text'),
    ('notifications','title','text'), ('notifications','body','text'), ('notifications','link_url','text'),
    ('notifications','read_at',tz), ('notifications','created_at',tz), ('notifications','updated_at',tz),
    ('outbound_messages','id','uuid'), ('outbound_messages','channel','text'), ('outbound_messages','to_address','text'),
    ('outbound_messages','user_id','uuid'), ('outbound_messages','notification_id','uuid'),
    ('outbound_messages','template','text'), ('outbound_messages','subject','text'), ('outbound_messages','body','text'),
    ('outbound_messages','status','text'), ('outbound_messages','attempts','integer'),
    ('outbound_messages','next_attempt_at',tz), ('outbound_messages','sent_at',tz),
    ('outbound_messages','provider_message_id','text'), ('outbound_messages','last_error','text'),
    ('outbound_messages','created_at',tz), ('outbound_messages','updated_at',tz),
    ('outbound_messages','payload','jsonb'), ('outbound_messages','is_mandatory','boolean'),  -- DB-11
    ('contact_messages','id','uuid'), ('contact_messages','name','text'), ('contact_messages','email','text'),
    ('contact_messages','phone','text'), ('contact_messages','subject','text'), ('contact_messages','message','text'),
    ('contact_messages','status','text'), ('contact_messages','assigned_to','uuid'), ('contact_messages','replied_at',tz),
    ('contact_messages','ip','inet'), ('contact_messages','user_agent','text'),
    ('contact_messages','created_at',tz), ('contact_messages','updated_at',tz),
    ('contact_messages','staff_note','text'),  -- DB-12
    ('site_settings_public_v','key','text'), ('site_settings_public_v','value','jsonb'),
    ('site_settings_public_v','updated_at',tz),
    ('leadership_v','committee_name','text'), ('leadership_v','person_id','uuid'), ('leadership_v','full_name','text'),
    ('leadership_v','position','text'), ('leadership_v','position_label','text'), ('leadership_v','position_rank','integer'),
    ('leadership_v','position_order','integer'), ('leadership_v','designation','text'), ('leadership_v','bio','text'),
    ('leadership_v','photo_storage_key','text'), ('leadership_v','public_email','text'), ('leadership_v','public_phone','text'),
    ('member_payments_v','user_id','uuid'), ('member_payments_v','member_id','uuid'), ('member_payments_v','invoice_id','uuid'),
    ('member_payments_v','invoice_no','text'), ('member_payments_v','purpose','text'),
    ('member_payments_v','description','text'), ('member_payments_v','total_poisha','bigint'),
    ('member_payments_v','invoice_status','text'), ('member_payments_v','due_on','date'),
    ('member_payments_v','paid_at',tz), ('member_payments_v','created_at',tz), ('member_payments_v','payment_id','uuid'),
    ('member_payments_v','payment_method','text'), ('member_payments_v','payment_amount_poisha','bigint'),
    ('member_payments_v','posted_at',tz), ('member_payments_v','receipt_no','text'),
    ('member_payments_v','receipt_pdf_storage_key','text'),
    ('finance_daily_v','day','date'), ('finance_daily_v','method','text'),
    ('finance_daily_v','payments_count','bigint'), ('finance_daily_v','amount_poisha','bigint');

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
