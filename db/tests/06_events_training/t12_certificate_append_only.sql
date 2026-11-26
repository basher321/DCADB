-- run_as: app
-- t12: a certificate's title cannot be changed; it cannot be deleted; the PDF fields can be
--      filled once, not changed afterwards.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; course uuid; enr uuid; c1 uuid; ok boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('e12@x.com', 'Fixed Cert', h) RETURNING id INTO uid;
  INSERT INTO dcab.training_courses (slug, title, mode, fee_public_poisha, status, published_at)
  VALUES ('t12-course', 'Fixed Course', 'online', 0, 'published', now()) RETURNING id INTO course;
  INSERT INTO dcab.training_enrolments (course_id, user_id, status, fee_poisha, completed_at)
  VALUES (course, uid, 'completed', 0, now()) RETURNING id INTO enr;
  INSERT INTO dcab.certificates (verify_code, kind, user_id, enrolment_id, title, recipient_name, issued_on)
  VALUES ('CCCCCCCCCCCCCCC2', 'training', uid, enr, 'Course Certificate', 'Fixed Cert', current_date) RETURNING id INTO c1;

  ok := false;
  BEGIN
    UPDATE dcab.certificates SET title = 'Better Title' WHERE id = c1;
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'certificates is append-only' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't12_certificate_append_only: title changed'; END IF;

  ok := false;
  BEGIN
    DELETE FROM dcab.certificates WHERE id = c1;
  EXCEPTION WHEN insufficient_privilege THEN ok := true;
            WHEN OTHERS THEN
              IF SQLERRM = 'certificates is append-only' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't12_certificate_append_only: certificate deleted'; END IF;

  UPDATE dcab.certificates SET pdf_storage_key = 'certs/c1.pdf', pdf_sha256 = repeat('d', 64) WHERE id = c1;
  ok := false;
  BEGIN
    UPDATE dcab.certificates SET pdf_storage_key = 'certs/c2.pdf', pdf_sha256 = repeat('e', 64) WHERE id = c1;
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'certificates is append-only' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't12_certificate_append_only: PDF replaced'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t12_certificate_append_only'; END $$;
