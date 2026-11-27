-- run_as: app
-- t01: DB-12 rules: one preferences row per user with defaults; no secrets in site settings;
--      a settings change keeps the old value as a revision; revisions are append-only;
--      notification kind 'general'; staff_note length; no DELETE for the app.
BEGIN;
DO $$
DECLARE uid uuid; sid uuid; ok boolean; n integer; e boolean; s boolean; v jsonb;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash)
  VALUES ('db12-t01@test.invalid', 'DB12 Test', '$argon2id$v=19$m=65536,t=3,p=4$c2FsdA$aGFzaA') RETURNING id INTO uid;

  INSERT INTO dcab.notification_preferences (user_id) VALUES (uid)
  RETURNING email_optional_enabled, sms_optional_enabled INTO e, s;
  IF NOT (e AND s) THEN RAISE EXCEPTION 't01_rules: preference defaults are not true'; END IF;
  ok := false;
  BEGIN
    INSERT INTO dcab.notification_preferences (user_id) VALUES (uid);
  EXCEPTION WHEN unique_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't01_rules: second preferences row accepted'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.site_settings (key, value) VALUES ('t01.bad', '{"note": "the password is x"}');
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't01_rules: secret-like value accepted'; END IF;

  INSERT INTO dcab.site_settings (key, value) VALUES ('t01.good', '"first"') RETURNING id INTO sid;
  UPDATE dcab.site_settings SET value = '"second"', updated_by = uid WHERE id = sid;
  UPDATE dcab.site_settings SET description = 'no value change' WHERE id = sid;
  SELECT count(*) INTO n FROM dcab.site_setting_revisions WHERE site_setting_id = sid;
  SELECT value INTO v FROM dcab.site_setting_revisions WHERE site_setting_id = sid;
  IF n <> 1 OR v <> '"first"'::jsonb THEN RAISE EXCEPTION 't01_rules: revision not kept (% rows)', n; END IF;
  ok := false;
  BEGIN
    UPDATE dcab.site_setting_revisions SET value = '"x"' WHERE site_setting_id = sid;
  EXCEPTION WHEN insufficient_privilege OR restrict_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't01_rules: revision was updated'; END IF;

  INSERT INTO dcab.notifications (user_id, kind, title) VALUES (uid, 'general', 'Hello');
  ok := false;
  BEGIN
    INSERT INTO dcab.notifications (user_id, kind, title) VALUES (uid, 'party', 'Hello');
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't01_rules: kind party accepted'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.contact_messages (name, email, subject, message, staff_note)
    VALUES ('Ab', 'a@b.co', 'Hello', 'Hello', repeat('x', 2001));
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't01_rules: long staff_note accepted'; END IF;

  FOREACH v IN ARRAY ARRAY['"notification_preferences"'::jsonb, '"site_setting_revisions"'::jsonb] LOOP
    ok := false;
    BEGIN
      EXECUTE format('DELETE FROM dcab.%I', v #>> '{}');
    EXCEPTION WHEN insufficient_privilege THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't01_rules: app could DELETE from %', v #>> '{}'; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t01_rules'; END $$;
