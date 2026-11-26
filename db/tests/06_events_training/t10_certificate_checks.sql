-- run_as: app
-- t10: certificate CHECKs reject training kind without enrolment, revoked without reason,
--      PDF key without hash, verify_code 'abc'; a correct certificate gets CERT-<year>-NNNNN.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  y text := to_char(now() AT TIME ZONE 'Asia/Dhaka', 'YYYY');
  uid uuid; course uuid; enr uuid; no text; ok boolean; s text;
  ins text := 'INSERT INTO dcab.certificates (verify_code, kind, user_id, enrolment_id, title, recipient_name, issued_on,'
              ' pdf_storage_key, pdf_sha256, status, revoked_at, revoke_reason)'
              ' VALUES (%L, ''training'', %L, %L, ''Course Certificate'', ''Cert Person'', current_date, %L, %L, %L, %L, %L)';
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('e10@x.com', 'Cert Person', h) RETURNING id INTO uid;
  INSERT INTO dcab.training_courses (slug, title, mode, fee_public_poisha, status, published_at)
  VALUES ('t10-course', 'Cert Course', 'online', 0, 'published', now()) RETURNING id INTO course;
  INSERT INTO dcab.training_enrolments (course_id, user_id, status, fee_poisha, completed_at)
  VALUES (course, uid, 'completed', 0, now()) RETURNING id INTO enr;

  FOREACH s IN ARRAY ARRAY[
    format(ins, 'AAAAAAAAAAAAAAA2', uid, NULL, NULL, NULL, 'valid', NULL, NULL),
    format(ins, 'AAAAAAAAAAAAAAA3', uid, enr, NULL, NULL, 'revoked', now(), NULL),
    format(ins, 'AAAAAAAAAAAAAAA4', uid, enr, 'certs/x.pdf', NULL, 'valid', NULL, NULL),
    format(ins, 'abc', uid, enr, NULL, NULL, 'valid', NULL, NULL)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't10_certificate_checks: accepted: %', s; END IF;
  END LOOP;

  INSERT INTO dcab.certificates (verify_code, kind, user_id, enrolment_id, title, recipient_name, issued_on)
  VALUES ('AAAAAAAAAAAAAAA5', 'training', uid, enr, 'Course Certificate', 'Cert Person', current_date)
  RETURNING certificate_no INTO no;
  IF no !~ ('^CERT-' || y || '-[0-9]{5}$') THEN RAISE EXCEPTION 't10_certificate_checks: bad certificate_no %', no; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t10_certificate_checks'; END $$;
