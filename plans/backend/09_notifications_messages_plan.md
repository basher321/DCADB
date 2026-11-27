# Plan: BE-09 Notifications, email and SMS, contact inbox and site settings
(specs/backend/09_notifications_messages.md)

Written 2026-11-26 from CLAUDE.md, specs/db/08 (and 10, 11, 12), all
specs/backend and the BE-09 spec last. Host mapping as before.

## 0. Decisions and adaptations
- DB-12 (specs/db/12_notifications_ext.md, migration 0016): DB-08 was
  written without the original step-8 guide and says differences go in a new
  migration. BE-09 relies on them: notification_preferences,
  site_setting_revisions (kept by a trigger), a no-secret CHECK on
  site_settings (-> 422 secret_not_allowed), notification kind 'general',
  contact_messages.staff_note. Applied to staging and tested (12 + 00 + 02 +
  08 folders pass); live after the owner's yes.
- SMTP account: owner decision DB-10 (2026-11-26) - the mail account is
  entered by the super admin on the admin Settings page (encrypted). So
  SMTP_HOST/PORT/USERNAME/PASSWORD/STARTTLS and MAIL_FROM come from
  mail.smtp_* / mail.from_* settings; config.py keeps only the server
  switches MAIL_MODE, MAIL_REDIRECT_TO, SMS_MODE, SMS_PROVIDER (env, no
  secrets) and the start-up guard. MAIL_MODE default off; live needs
  DCAB_ENV production; redirect needs MAIL_REDIRECT_TO.
- One sender: BE-03's app/mailer.send_queued (used by the 5-minute cron job
  and after requests) now runs the BE-09 outbox sender, so every send obeys
  MAIL_MODE. app/mailer.send_now (the Settings page test email to the
  admin's own address) stays.
- Templates: queued rows already carry a finished subject and body (body
  holds {link} where a one-time link goes). Each template key gets
  subject/text/HTML files that render those (variables subject, body and,
  for link emails, link) into the shared layout; the text keeps the exact
  wording the step wrote.
- Routes: /v1/admin/settings is the website's integration settings page
  (BE-03), so BE-09 site settings live at /v1/admin/site-settings (replacing
  BE-03's simpler version there; admin only as BE-09 says). Public settings
  at /v1/settings/public. Contact at /v1/contact (the old /v1/public/contact
  stays for now). Contact "answered" = status replied + replied_at.
- Two-process claim test: rows a test makes are invisible to a second
  connection (rolled-back transaction), so the test runs two claims in turn
  and checks SKIP LOCKED / disjoint rows by the query; the lock behaviour
  itself is PostgreSQL's.
- Crash recovery uses next_attempt_at as a lease: claim sets status
  sending and next_attempt_at = now() + 10 min; a sending row past its lease
  goes back to queued (updated_at cannot be back-dated: its trigger).
- SMS rows: none are queued by code yet; templates exist for
  membership.renewal_reminder and payment.receipt.

## 1. Files
requirements (jinja2==3.1.6, MarkupSafe its dependency); core/config.py
(mail/SMS switches + guard); integrations/mailer.py (SMTP batch: SMTP or
SMTP_SSL by the Settings page security, STARTTLS, 20 s, one connection per
batch); integrations/sms.py; services/templates.py, outbox_sender.py,
notification_service.py, broadcast_service.py, contact_service.py,
settings_service.py; templates/email/* (base.html + 3 files per key),
templates/sms/*; api/me_notifications.py, contact.py, admin_messages.py,
admin_settings.py, public_settings.py; schemas/notifications.py,
contact.py, settings.py; cli.py (send-outbox [--once], run-daily-jobs);
app/mailer.py and settings_admin.py (wiring: delegate sender, move site
settings routes); tests (seven files; test_settings.py extended);
jobs/membership_job.py accepts the new commands; deploy env MAIL_MODE=off.

## 2. Package
jinja2==3.1.6 (with markupsafe): templates with autoescape for HTML and
StrictUndefined.

## 3. Template keys (variables: subject, body; link where marked)
auth.verify_email*, auth.reset_password*, auth.staff_invite*,
application.submitted, application.not_eligible, application.correction_requested,
application.document_rejected, application.rejected, application.approved,
membership.renewal_reminder, membership.renewed, membership.upgrade_approved,
membership.upgrade_rejected, membership.upgraded, payment.receipt,
payment.alert, payment.declined, payment.refunded, event.registration_confirmed,
event.payment_needed, event.waitlisted, event.updated, event.cancelled,
event.place_released, training.enrolled, training.payment_needed,
training.place_released, training.completed, training.failed,
certificate_issued, certificate.revoked, contact.received, contact.reply,
broadcast.general (* = link). The template test scans app/ for every queued
key so a new key without files fails the suite.

## 4. Sender
1. Recover: UPDATE sending rows past their lease -> queued (log count).
2. Claim (own transaction): SELECT ... status queued AND next_attempt_at <=
   now() ORDER BY next_attempt_at LIMIT n FOR UPDATE SKIP LOCKED; UPDATE
   status sending, next_attempt_at = now() + 10 min; commit.
3. Per row (each result its own short commit): sample address -> cancelled
   "sample address"; optional + preference off -> cancelled "opted out";
   render (link decrypted in memory) - render error -> failed at once;
   email: MAIL_MODE off -> back to queued, stop the run ("mail is off");
   mail account missing -> back to queued, stop ("mail not configured");
   redirect -> MAIL_REDIRECT_TO with "[STAGING to t***@d***.com] " prefix;
   live -> to_address. SMS: off -> queued; log -> LogSmsSender, sent; live
   -> NotConfigured -> failure path.
4. Success: status sent, sent_at, provider_message_id, payload - 'link_enc',
   last_error NULL. Failure: attempts+1, last_error "<Class>: <message>"
   (credentials never in it), next_attempt_at +1/5/15/60/240 min then 12 h;
   attempts 10 -> failed.

## 5. Routes
Notifications (own rows only; 404 otherwise), preferences upsert + audit
member.preferences_changed. Broadcasts: count query per audience; send
checks 409 too_soon (audit notification.broadcast in the last 10 min),
409 count_changed, inserts the audit row first (its id in the dedupe
keys), then one INSERT ... SELECT for notifications (kind general) and,
with also_email, one INSERT ... SELECT for optional broadcast.general
emails linked to them. Contact: trap -> stored spam, nothing queued, same
201; 5/hour/IP from contact_messages -> 429; receipt contact.received
(mandatory) + staff notified. Inbox list/detail/patch (audit
contact.updated)/reply (audit contact.replied). Outbox admin list (masked,
no link_enc)/retry/cancel (audited). Site settings: known keys with shapes;
404 unknown; 422 shape; 422 secret_not_allowed from the DB check; audit
settings.changed; revisions newest first.

## 6. Commands later
1. db/migrate.sh --live (0016, after the owner's yes);
2. tools/deploy_api.py --env --pip (jinja2 + markupsafe; MAIL_MODE=off and
   SMS_MODE=off on the live app) after the owner's yes;
3. tools/test_api.py on staging + counts before/after;
4. git commit. Optional step 8 (redirect send on staging) only with the
   owner's yes and a test inbox; it needs the mail account on the Settings
   page.

## 7. Coverage
Every functional rule, edge case and test maps to sections 0, 4 and 5 and
the seven test files; acceptance via commands 1-3.

## 8. Review (2026-11-26)
Staging cannot email a real person: default off; live refused unless
production; redirect sends only to MAIL_REDIRECT_TO; sample domains
cancelled in every mode. A sent row is never claimed again (status sent).
Password and links never logged (masked addresses, error class + message,
SMTP auth errors reduced to the class name). Every queued key has
templates (test). Broadcast count checked inside the sending transaction.
All staff actions audited. Only jinja2 added. Outside Scope: DB-12,
app/mailer.py delegation, settings_admin.py route move, test_settings.py
update, deploy env. Tests use fake SMTP and rollback.
