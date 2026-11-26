-- run_as: app
-- t01: invoices, payments, refunds and gateway_events have exactly the Contract columns.
DO $$
DECLARE missing text; extra text;
  objs text[] := ARRAY['invoices','payments','refunds','gateway_events'];
  tz text := 'timestamp with time zone';
BEGIN
  CREATE TEMP TABLE t01_expected (table_name text, column_name text, data_type text) ON COMMIT DROP;
  INSERT INTO t01_expected VALUES
    ('invoices','id','uuid'), ('invoices','invoice_no','text'), ('invoices','user_id','uuid'),
    ('invoices','member_id','uuid'), ('invoices','purpose','text'), ('invoices','application_id','uuid'),
    ('invoices','membership_period_id','uuid'), ('invoices','change_request_id','uuid'),
    ('invoices','description','text'), ('invoices','total_poisha','bigint'), ('invoices','status','text'),
    ('invoices','due_on','date'), ('invoices','paid_at',tz), ('invoices','cancelled_at',tz),
    ('invoices','cancel_reason','text'), ('invoices','created_by','uuid'),
    ('invoices','created_at',tz), ('invoices','updated_at',tz),
    -- added by DB-06 (0011_events_training.sql)
    ('invoices','event_registration_id','uuid'), ('invoices','training_enrolment_id','uuid'),
    ('payments','id','uuid'), ('payments','invoice_id','uuid'), ('payments','method','text'),
    ('payments','amount_poisha','bigint'), ('payments','status','text'), ('payments','external_txn_id','text'),
    ('payments','payer_account','text'), ('payments','sslcz_tran_id','text'), ('payments','sslcz_val_id','text'),
    ('payments','sslcz_bank_tran_id','text'), ('payments','sslcz_card_type','text'),
    ('payments','submitted_by','uuid'), ('payments','verified_by','uuid'), ('payments','verified_at',tz),
    ('payments','posted_at',tz), ('payments','failure_reason','text'), ('payments','note','text'),
    ('payments','created_at',tz), ('payments','updated_at',tz),
    ('refunds','id','uuid'), ('refunds','payment_id','uuid'), ('refunds','amount_poisha','bigint'),
    ('refunds','reason','text'), ('refunds','method','text'), ('refunds','reference','text'),
    ('refunds','approved_by','uuid'), ('refunds','approved_at',tz), ('refunds','created_at',tz),
    ('gateway_events','id','uuid'), ('gateway_events','provider','text'), ('gateway_events','kind','text'),
    ('gateway_events','tran_id','text'), ('gateway_events','val_id','text'), ('gateway_events','payload','jsonb'),
    ('gateway_events','payload_sha256','text'), ('gateway_events','remote_ip','inet'),
    ('gateway_events','received_at',tz), ('gateway_events','result','text'),
    ('gateway_events','processed_at',tz), ('gateway_events','payment_id','uuid'),
    ('gateway_events','note','text'), ('gateway_events','created_at',tz), ('gateway_events','updated_at',tz);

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
