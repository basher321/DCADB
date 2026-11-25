-- run_as: app
-- t07: app can insert an audit row with a NULL (system) actor; action 'Member Approved' is rejected.
BEGIN;
DO $$
DECLARE ok boolean;
BEGIN
  INSERT INTO dcab.audit_logs (action, entity_type, entity_id, summary, details)
  VALUES ('member.approved', 'member', dcab.gen_random_uuid(), 'System approved a test member', '{"test": true}');

  ok := false;
  BEGIN
    INSERT INTO dcab.audit_logs (action, summary) VALUES ('Member Approved', 'bad action format');
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't07_audit_insert: action ''Member Approved'' accepted'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t07_audit_insert'; END $$;
