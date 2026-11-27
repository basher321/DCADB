-- DB-12 Notification preferences, settings history, contact notes (specs/db/12_notifications_ext.md).
-- Additive; applied by db/migrate.sh as dcenter_migrator inside one transaction.

-- 1. notification_preferences ----------------------------------------------------------------
CREATE TABLE dcab.notification_preferences (
  id                      uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  user_id                 uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  email_optional_enabled  boolean NOT NULL DEFAULT true,
  sms_optional_enabled    boolean NOT NULL DEFAULT true,
  created_at              timestamptz NOT NULL DEFAULT now(),
  updated_at              timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT notification_preferences_user_key UNIQUE (user_id)
);
CREATE TRIGGER notification_preferences_set_updated_at BEFORE UPDATE ON dcab.notification_preferences
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 2. site_setting_revisions ------------------------------------------------------------------
CREATE TABLE dcab.site_setting_revisions (
  id               uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  site_setting_id  uuid NOT NULL REFERENCES dcab.site_settings (id) ON DELETE RESTRICT,
  key              text NOT NULL,
  value            jsonb NOT NULL,
  changed_by       uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX site_setting_revisions_setting_idx ON dcab.site_setting_revisions (site_setting_id, created_at DESC);
CREATE INDEX site_setting_revisions_changed_by_idx ON dcab.site_setting_revisions (changed_by);

CREATE FUNCTION dcab.site_settings_keep_revision() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO dcab.site_setting_revisions (site_setting_id, key, value, changed_by)
  VALUES (OLD.id, OLD.key, OLD.value, NEW.updated_by);
  RETURN NULL;
END
$$;
CREATE TRIGGER site_settings_keep_revision AFTER UPDATE OF value ON dcab.site_settings
  FOR EACH ROW WHEN (OLD.value IS DISTINCT FROM NEW.value)
  EXECUTE PROCEDURE dcab.site_settings_keep_revision();

CREATE FUNCTION dcab.site_setting_revisions_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'site_setting_revisions is append-only' USING ERRCODE = 'restrict_violation';
END
$$;
CREATE TRIGGER site_setting_revisions_append_only BEFORE UPDATE OR DELETE ON dcab.site_setting_revisions
  FOR EACH ROW EXECUTE PROCEDURE dcab.site_setting_revisions_append_only();

-- 3. site settings never hold secrets ----------------------------------------------------------
ALTER TABLE dcab.site_settings ADD CONSTRAINT site_settings_no_secret
  CHECK (value::text !~* '(password|passwd|secret|api[_-]?key|private[_-]?key)') NOT VALID;
ALTER TABLE dcab.site_settings VALIDATE CONSTRAINT site_settings_no_secret;

-- 4. notifications.kind adds 'general' (announcements) ------------------------------------------
ALTER TABLE dcab.notifications DROP CONSTRAINT notifications_kind_valid;
ALTER TABLE dcab.notifications ADD CONSTRAINT notifications_kind_valid CHECK (kind IN (
  'application', 'payment', 'membership', 'event', 'training', 'certificate', 'notice', 'system', 'general')) NOT VALID;
ALTER TABLE dcab.notifications VALIDATE CONSTRAINT notifications_kind_valid;

-- 5. contact_messages.staff_note -----------------------------------------------------------------
ALTER TABLE dcab.contact_messages ADD COLUMN staff_note text NULL
  CONSTRAINT contact_messages_staff_note_length CHECK (char_length(staff_note) <= 2000);

-- Guards (CLAUDE.md, specs/db/03c_owner_guards.md) and grants -------------------------------------
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['notification_preferences', 'site_setting_revisions'] LOOP
    EXECUTE format('CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
    EXECUTE format('CREATE TRIGGER _guard_owner_only BEFORE DELETE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
  END LOOP;
END
$$;

REVOKE UPDATE ON dcab.site_setting_revisions FROM dcenter_app;
REVOKE ALL ON FUNCTION dcab.site_settings_keep_revision() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.site_setting_revisions_append_only() FROM PUBLIC;
