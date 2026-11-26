-- run_as: app
-- t05: application status CHECKs keep submitted_at, reviewer and decision note consistent.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  ins text := 'INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name, status,'
              ' submitted_at, reviewed_by_user_id, reviewed_at, decision_note) VALUES (%L, %L, ''S P'', %L, %L, %L, %L, %L)';
  uid uuid; rev uuid; cat uuid; ok boolean; s text;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t05@x.com', 'State Person', h) RETURNING id INTO uid;
  INSERT INTO dcab.users (email, full_name, password_hash, role) VALUES ('t05r@x.com', 'State Reviewer', h, 'admin') RETURNING id INTO rev;
  SELECT id INTO cat FROM dcab.membership_categories WHERE code = 'student';

  FOREACH s IN ARRAY ARRAY[
    format(ins, uid, cat, 'draft', now(), NULL, NULL, NULL),
    format(ins, uid, cat, 'submitted', NULL, NULL, NULL, NULL),
    format(ins, uid, cat, 'under_review', NULL, NULL, NULL, NULL),
    format(ins, uid, cat, 'approved', now(), NULL, NULL, NULL),
    format(ins, uid, cat, 'approved', now(), rev, NULL, NULL),
    format(ins, uid, cat, 'rejected', now(), rev, now(), NULL),
    format(ins, uid, cat, 'correction_requested', now(), NULL, NULL, NULL)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't05_application_states: accepted: %', s; END IF;
  END LOOP;

  -- correct closed rows are accepted (closed rows do not count as open applications)
  EXECUTE format(ins, uid, cat, 'approved', now(), rev, now(), NULL);
  EXECUTE format(ins, uid, cat, 'rejected', now(), rev, now(), 'Not eligible');
  EXECUTE format(ins, uid, cat, 'withdrawn', NULL, NULL, NULL, NULL);
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t05_application_states'; END $$;
