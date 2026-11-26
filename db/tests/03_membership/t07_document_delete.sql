-- run_as: app
-- t07: app may delete a document of a draft application, not one of a submitted application.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; cat uuid; app uuid; d1 uuid; d2 uuid; n int; ok boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t07@x.com', 'Doc Person', h) RETURNING id INTO uid;
  SELECT id INTO cat FROM dcab.membership_categories WHERE code = 'general';
  INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name)
  VALUES (uid, cat, 'Doc Person') RETURNING id INTO app;
  INSERT INTO dcab.application_documents (application_id, kind, storage_key, original_filename, content_type, size_bytes, sha256, uploaded_by_user_id)
  VALUES (app, 'photo', 't07/photo.jpg', 'photo.jpg', 'image/jpeg', 1000, repeat('a', 64), uid) RETURNING id INTO d1;
  INSERT INTO dcab.application_documents (application_id, kind, storage_key, original_filename, content_type, size_bytes, sha256, uploaded_by_user_id)
  VALUES (app, 'national_id', 't07/nid.pdf', 'nid.pdf', 'application/pdf', 2000, repeat('b', 64), uid) RETURNING id INTO d2;

  DELETE FROM dcab.application_documents WHERE id = d1;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 1 THEN RAISE EXCEPTION 't07_document_delete: draft document was not deleted'; END IF;

  UPDATE dcab.membership_applications SET status = 'submitted', submitted_at = now() WHERE id = app;
  ok := false;
  BEGIN
    DELETE FROM dcab.application_documents WHERE id = d2;
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'application_documents is locked' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't07_document_delete: deleted a document of a submitted application'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t07_document_delete'; END $$;
