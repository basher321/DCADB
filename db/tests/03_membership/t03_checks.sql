-- run_as: app
-- t03: CHECK constraints reject bad values in every membership table.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  sha text := repeat('a', 64);
  doc text := 'INSERT INTO dcab.application_documents (application_id, kind, storage_key, original_filename,'
              ' content_type, size_bytes, sha256, uploaded_by_user_id) VALUES (%L, %L, %L, ''a.pdf'', %L, %s, %L, %L)';
  uid uuid; u2 uuid; cat uuid; app uuid; mem uuid; ok boolean; s text;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t03m@x.com', 'Check Person', h) RETURNING id INTO uid;
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t03n@x.com', 'Other Person', h) RETURNING id INTO u2;
  SELECT id INTO cat FROM dcab.membership_categories WHERE code = 'professional';
  INSERT INTO dcab.membership_applications (applicant_user_id, category_id, full_name)
  VALUES (uid, cat, 'Check Person') RETURNING id INTO app;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name)
  VALUES ('DCAB-2099-0001', uid, cat, 'Check Person') RETURNING id INTO mem;

  FOREACH s IN ARRAY ARRAY[
    'INSERT INTO dcab.membership_categories (code, name, fee_poisha, billing_period, validity_months) VALUES (''Bad Code'', ''X1'', 1, ''annual'', 12)',
    'INSERT INTO dcab.membership_categories (code, name, fee_poisha, billing_period, validity_months) VALUES (''neg_fee'', ''X2'', -1, ''annual'', 12)',
    'INSERT INTO dcab.membership_categories (code, name, fee_poisha, billing_period, validity_months) VALUES (''one_valid'', ''X3'', 1, ''one_time'', 12)',
    'INSERT INTO dcab.membership_categories (code, name, fee_poisha, billing_period, validity_months) VALUES (''annual_none'', ''X4'', 1, ''annual'', NULL)',
    'INSERT INTO dcab.membership_categories (code, name, fee_poisha, billing_period, validity_months, required_document_kinds) VALUES (''bad_doc'', ''X5'', 1, ''annual'', 12, ARRAY[''selfie''])',
    format('UPDATE dcab.membership_applications SET status = %L WHERE id = %L', 'pending', app),
    format('UPDATE dcab.membership_applications SET phone = %L WHERE id = %L', '01712345678', app),
    format('UPDATE dcab.membership_applications SET form_data = %L WHERE id = %L', '[1]', app),
    format(doc, app, 'photo', 'a/1.pdf', 'application/pdf', 6291456, sha, uid),
    format(doc, app, 'photo', 'a/2.gif', 'image/gif', 10, sha, uid),
    format(doc, app, 'photo', '../x', 'application/pdf', 10, sha, uid),
    format(doc, app, 'photo', 'a/..x', 'application/pdf', 10, sha, uid),
    format(doc, app, 'photo', repeat('k', 301), 'application/pdf', 10, sha, uid),
    format('UPDATE dcab.members SET photo_storage_key = %L WHERE id = %L', 'Photos/A.jpg', mem),
    format(doc, app, 'photo', 'a/3.pdf', 'application/pdf', 10, 'XYZ', uid),
    format(doc, app, 'selfie', 'a/4.pdf', 'application/pdf', 10, sha, uid),
    format('UPDATE dcab.members SET status = %L WHERE id = %L', 'terminated', mem),
    format('UPDATE dcab.members SET valid_until = joined_on - 1 WHERE id = %L', mem),
    format('UPDATE dcab.members SET status = %L WHERE id = %L', 'gone', mem),
    format('INSERT INTO dcab.members (member_no, user_id, category_id, display_name) VALUES (%L, %L, %L, ''Other'')', 'NA-2026-0142', u2, cat),
    format('INSERT INTO dcab.member_id_cards (member_id, verify_code) VALUES (%L, ''short'')', mem),
    format('INSERT INTO dcab.member_id_cards (member_id, verify_code, revoked_at) VALUES (%L, %L, now())', mem, repeat('b', 22)),
    format('INSERT INTO dcab.member_id_cards (member_id, verify_code, status, revoked_at) VALUES (%L, %L, ''revoked'', now())', mem, repeat('c', 22)),
    'INSERT INTO dcab.member_number_counters (year) VALUES (1999)'] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't03_checks: accepted: %', s; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t03_checks'; END $$;
