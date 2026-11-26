-- run_as: app
-- t11: a second valid certificate for one enrolment fails; revoke then re-issue succeeds;
--      certificate_verification_v shows the revoked one as not valid and has no user_id column.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; course uuid; enr uuid; c1 uuid; ok boolean; v boolean; leaked text;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('e11@x.com', 'Reissue Person', h) RETURNING id INTO uid;
  INSERT INTO dcab.training_courses (slug, title, mode, fee_public_poisha, status, published_at)
  VALUES ('t11-course', 'Reissue Course', 'online', 0, 'published', now()) RETURNING id INTO course;
  INSERT INTO dcab.training_enrolments (course_id, user_id, status, fee_poisha, completed_at)
  VALUES (course, uid, 'completed', 0, now()) RETURNING id INTO enr;
  INSERT INTO dcab.certificates (verify_code, kind, user_id, enrolment_id, title, recipient_name, issued_on)
  VALUES ('BBBBBBBBBBBBBBB2', 'training', uid, enr, 'Course Certificate', 'Reissu Person', current_date) RETURNING id INTO c1;

  ok := false;
  BEGIN
    INSERT INTO dcab.certificates (verify_code, kind, user_id, enrolment_id, title, recipient_name, issued_on)
    VALUES ('BBBBBBBBBBBBBBB3', 'training', uid, enr, 'Course Certificate', 'Reissue Person', current_date);
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't11_certificate_reissue: second valid certificate accepted'; END IF;

  UPDATE dcab.certificates SET status = 'revoked', revoked_at = now(), revoke_reason = 'Name misspelt' WHERE id = c1;
  INSERT INTO dcab.certificates (verify_code, kind, user_id, enrolment_id, title, recipient_name, issued_on)
  VALUES ('BBBBBBBBBBBBBBB4', 'training', uid, enr, 'Course Certificate', 'Reissue Person', current_date);

  SELECT is_valid INTO v FROM dcab.certificate_verification_v WHERE verify_code = 'BBBBBBBBBBBBBBB2';
  IF v IS NOT FALSE THEN RAISE EXCEPTION 't11_certificate_reissue: revoked certificate shown valid'; END IF;
  SELECT is_valid INTO v FROM dcab.certificate_verification_v WHERE verify_code = 'BBBBBBBBBBBBBBB4';
  IF v IS NOT TRUE THEN RAISE EXCEPTION 't11_certificate_reissue: re-issued certificate not valid'; END IF;

  SELECT string_agg(column_name::text, ', ') INTO leaked FROM information_schema.columns
  WHERE table_schema = 'dcab' AND table_name = 'certificate_verification_v' AND column_name IN ('user_id', 'member_id');
  IF leaked IS NOT NULL THEN RAISE EXCEPTION 't11_certificate_reissue: view exposes %', leaked; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t11_certificate_reissue'; END $$;
