-- run_as: app
-- t13: the main finance lookups each use an index of their table (enable_seqscan off).
BEGIN;
SET LOCAL enable_seqscan = off;
DO $$
DECLARE
  z text := '''00000000-0000-4000-8000-000000000000''';
  checks text[][] := ARRAY[
    ARRAY['a user''s invoices', 'invoices_',
          'SELECT id FROM dcab.invoices WHERE user_id = ' || z || ' ORDER BY created_at DESC LIMIT 20'],
    ARRAY['open invoices by due date', 'invoices_',
          'SELECT id FROM dcab.invoices WHERE status = ''open'' AND due_on < ''2099-01-01'''],
    ARRAY['payment by sslcz_tran_id', 'payments_',
          'SELECT id FROM dcab.payments WHERE sslcz_tran_id = ''DCAB-TX-0001'''],
    ARRAY['manual payment by transaction ID', 'payments_',
          'SELECT id FROM dcab.payments WHERE method = ''bkash_manual'' AND upper(external_txn_id) = ''ABC12345'''
          || ' AND external_txn_id IS NOT NULL AND status <> ''rejected'''],
    ARRAY['finance review queue', 'payments_',
          'SELECT id FROM dcab.payments WHERE status = ''pending'' ORDER BY created_at LIMIT 50'],
    ARRAY['gateway events by tran_id', 'gateway_events_',
          'SELECT id FROM dcab.gateway_events WHERE tran_id = ''DCAB-TX-0001''']];
  i int; r record; plan text;
BEGIN
  FOR i IN 1 .. array_length(checks, 1) LOOP
    plan := '';
    FOR r IN EXECUTE 'EXPLAIN ' || checks[i][3] LOOP plan := plan || r."QUERY PLAN" || E'\n'; END LOOP;
    IF plan !~ ('Index (Only )?Scan( Backward)? using ' || checks[i][2])
       AND plan !~ ('Bitmap Index Scan on ' || checks[i][2]) THEN
      RAISE EXCEPTION 't13_index_plans: % does not use an index: %', checks[i][1], plan;
    END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t13_index_plans'; END $$;
