-- run_as: app
-- t05: new application CHECKs reject bad values; document status replaced is accepted.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; cat uuid; app uuid; doc uuid; ok boolean; s text;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t05x@x.com', 'Check Applicant', h) RETURNING id INTO uid;
  SELECT id INTO cat FROM dcab.membership_categories WHERE code = 'general';
  INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name)
  VALUES (uid, cat, 'Check Applicant') RETURNING id INTO app;

  FOREACH s IN ARRAY ARRAY[
    format('UPDATE dcab.membership_applications SET status = ''changes_requested'', submitted_at = now(), decision_note = ''x'' WHERE id = %L', app),
    format('UPDATE dcab.membership_applications SET division = ''comilla'' WHERE id = %L', app),
    format('UPDATE dcab.membership_applications SET experience_years = 80 WHERE id = %L', app),
    format('UPDATE dcab.membership_applications SET eligibility_result = ''eligible'' WHERE id = %L', app),
    format('UPDATE dcab.membership_applications SET status = ''eligibility_failed'', submitted_at = now(), eligibility_result = ''eligible'', eligibility_checked_at = now() WHERE id = %L', app),
    format('UPDATE dcab.membership_applications SET status = ''correction_requested'', submitted_at = now() WHERE id = %L', app),
    format('UPDATE dcab.membership_applications SET application_no = ''APP-2026-1'' WHERE id = %L', app),
    format('UPDATE dcab.membership_applications SET fee_poisha = -1 WHERE id = %L', app)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't05_application_checks: accepted: %', s; END IF;
  END LOOP;

  -- correct rows are accepted
  UPDATE dcab.membership_applications
     SET status = 'eligibility_failed', submitted_at = now(), eligibility_result = 'not_eligible',
         eligibility_checked_at = now(), division = 'sylhet', experience_years = 70
   WHERE id = app;
  UPDATE dcab.membership_applications SET status = 'correction_requested', correction_note = 'Upload NID' WHERE id = app;
  INSERT INTO dcab.application_documents (application_id, kind, storage_key, original_filename, content_type, size_bytes, sha256, uploaded_by_user_id)
  VALUES (app, 'photo', 't05x/p.jpg', 'p.jpg', 'image/jpeg', 10, repeat('a', 64), uid) RETURNING id INTO doc;
  UPDATE dcab.application_documents SET status = 'replaced' WHERE id = doc;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t05_application_checks'; END $$;
