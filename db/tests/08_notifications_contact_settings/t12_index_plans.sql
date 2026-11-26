-- run_as: app
-- t12: notifications, the sending queue, the contact inbox, the finance report and a user's
--      payments each use an index (enable_seqscan off).
BEGIN;
SET LOCAL enable_seqscan = off;
DO $$
DECLARE
  z text := '''00000000-0000-4000-8000-000000000000''';
  checks text[][] := ARRAY[
    ARRAY['newest notifications', 'notifications_',
          'SELECT * FROM dcab.notifications WHERE user_id = ' || z || ' ORDER BY created_at DESC LIMIT 20'],
    ARRAY['unread count', 'notifications_',
          'SELECT count(*) FROM dcab.notifications WHERE user_id = ' || z || ' AND read_at IS NULL'],
    ARRAY['sending queue', 'outbound_messages_',
          'SELECT id FROM dcab.outbound_messages WHERE status = ''queued'' AND next_attempt_at <= now() ORDER BY next_attempt_at LIMIT 50'],
    ARRAY['contact inbox', 'contact_messages_',
          'SELECT id FROM dcab.contact_messages WHERE status = ''new'' ORDER BY created_at DESC LIMIT 50'],
    ARRAY['finance last 30 days', 'payments_',
          'SELECT * FROM dcab.finance_daily_v WHERE day >= (now() AT TIME ZONE ''Asia/Dhaka'')::date - 30'],
    ARRAY['a user''s payments', 'invoices_',
          'SELECT * FROM dcab.member_payments_v WHERE user_id = ' || z]];
  i int; r record; plan text;
BEGIN
  FOR i IN 1 .. array_length(checks, 1) LOOP
    plan := '';
    FOR r IN EXECUTE 'EXPLAIN ' || checks[i][3] LOOP plan := plan || r."QUERY PLAN" || E'\n'; END LOOP;
    IF plan !~ ('Index (Only )?Scan( Backward)? using ' || checks[i][2])
       AND plan !~ ('Bitmap Index Scan on ' || checks[i][2]) THEN
      RAISE EXCEPTION 't12_index_plans: % does not use an index: %', checks[i][1], plan;
    END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t12_index_plans'; END $$;
