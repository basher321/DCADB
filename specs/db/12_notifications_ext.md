# DB-12 Notification preferences, settings history, contact notes (for BE-09)

Why: specs/db/08_notifications_contact_settings.md was written without the
original step-8 guide and says "If the original step-8 guide differs, the
differences go in a new migration." The BE-09 guide (2026-11-26) relies on
what that guide had: per-person notification preferences, a history of site
setting changes, a database rule that site settings hold no secrets, a
"general" notification kind for announcements and a staff note on contact
messages. Applied migrations are never edited, so this is one additive
migration.

Scope: db/migrations/0016_notifications_ext.sql,
db/tests/12_notifications_ext/t01_rules.sql. Only additions; one CHECK on
notifications.kind is replaced by a wider list (all existing values stay valid).

Contract (schema dcab; CLAUDE.md conventions; guards on every new table)
1. notification_preferences
   id uuid PK; user_id uuid NOT NULL UNIQUE FK users; email_optional_enabled
   boolean NOT NULL DEFAULT true; sms_optional_enabled boolean NOT NULL
   DEFAULT true; created_at, updated_at (trigger). No row = both enabled.
   Guards: _guard_truncate, _guard_owner_only (no DELETE for the app).
2. site_setting_revisions (append-only history)
   id uuid PK; site_setting_id uuid NOT NULL FK site_settings, indexed with
   created_at; key text NOT NULL; value jsonb NOT NULL (the value before the
   change); changed_by uuid NULL FK users, indexed; created_at.
   Trigger site_settings_keep_revision AFTER UPDATE OF value ON site_settings
   (when the value changes): inserts OLD.value with NEW.updated_by.
   Trigger site_setting_revisions_append_only: UPDATE or DELETE raises
   'site_setting_revisions is append-only'. Guards as above.
3. site_settings: CHECK site_settings_no_secret: the value's text must not
   match (?i)(password|passwd|secret|api[_-]?key|private[_-]?key) - added NOT
   VALID, then VALIDATED.
4. notifications.kind adds 'general' (constraint replaced NOT VALID, then
   VALIDATED).
5. contact_messages: staff_note text NULL, CHECK length <= 2000.

Tests: t01 (app) preferences one row per user and defaults; settings value
with "password" refused (check_violation site_settings_no_secret); updating
a setting writes one revision with the old value; revisions cannot be
updated; kind 'general' accepted, 'party' refused; staff_note too long
refused; the app cannot DELETE from the two new tables.
Regression: all folders.
