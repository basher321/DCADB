# BE-09 Notifications, email and SMS, contact inbox and site settings

Purpose
Deliver what the platform queues (emails now, SMS when a provider is chosen)
safely and exactly once, give members their notifications and preferences,
let staff send announcements, answer contact messages and edit site
settings, and give the server one command for all daily jobs, using the
DB-08 tables.

Scope
Exactly these files and changes, nothing else:
- backend/requirements.txt: add jinja2, pinned with ==.
- backend/app/core/config.py: MAIL_MODE (off|redirect|live, default off),
  MAIL_REDIRECT_TO, MAIL_FROM, SMTP_HOST, SMTP_PORT (587), SMTP_USERNAME,
  SMTP_PASSWORD, SMTP_STARTTLS (true), SMS_MODE (off|log|live, default off),
  SMS_PROVIDER (none). The app refuses to start when MAIL_MODE or SMS_MODE is
  live and DCAB_ENV is not production, or when MAIL_MODE is redirect without
  MAIL_REDIRECT_TO.
- backend/app/integrations/mailer.py   SMTP sending with smtplib (standard
  library), STARTTLS, 20 s timeout.
- backend/app/integrations/sms.py      SmsSender interface; LogSmsSender
  (writes "sms to +8801*****678: <template_key>" to the log, never the
  text); LiveSmsSender raises NotConfigured until a provider step exists.
- backend/app/services/outbox_sender.py   claim, render, send, retry.
- backend/app/services/templates.py       Jinja2 environment (autoescape
  on for HTML, StrictUndefined).
- backend/app/templates/email/<template_key>.subject.txt, .txt, .html for
  every template_key queued anywhere in backend/app (find them all with a
  search and list them in the plan). HTML uses one shared base layout in the
  reference colours (navy #13294b header, green #1b6b5f buttons), inline
  styles only, no images from outside.
- backend/app/templates/sms/<template_key>.txt for keys that may go by SMS
  (at least auth.verify_email is email-only; renewal reminder and payment
  receipt have SMS texts under 160 characters).
- backend/app/services/notification_service.py, broadcast_service.py,
  contact_service.py, settings_service.py
- backend/app/api/me_notifications.py, contact.py, admin_messages.py,
  admin_settings.py, public_settings.py
- backend/app/schemas/notifications.py, contact.py, settings.py
- backend/app/cli.py: add send-outbox [--once] and run-daily-jobs.
- backend/tests/test_outbox_sender.py, test_templates.py,
  test_notifications.py, test_broadcast.py, test_contact.py,
  test_settings.py, test_daily_jobs.py
- Additions to .env.example (dummy values only); main.py wiring only.
No SMS provider integration, no scheduling (systemd or cron), no frontend,
no database change.

Contract
1. Outbox sender (app/services/outbox_sender.py)
   - claim(conn, limit=50): in one short transaction, select queued rows
     with next_attempt_at <= now, ordered by next_attempt_at, FOR UPDATE SKIP
     LOCKED, set them to sending, commit. Rows stuck in sending for more than
     10 minutes are first put back to queued (crash recovery).
   - For each claimed row, outside any open transaction:
     - Email to an address ending in @example.test or @test.invalid (the
       staging sample and test addresses), in any mode: status cancelled,
       last_error "sample address", nothing sent. This keeps the 50,000
       sample messages from flooding the redirect inbox.
     - Optional (is_mandatory false) and the user's preference for that
       channel is off: status cancelled, last_error "opted out".
     - Render the template with the payload. link_enc is decrypted with
       OUTBOX_LINK_KEY into the variable link only in memory.
     - Email: MAIL_MODE off -> leave queued and stop the run with a log line
       "mail is off"; redirect -> send to MAIL_REDIRECT_TO with the subject
       prefixed "[STAGING to <original address masked: t***@d***.com>] ";
       live -> send to to_address. From MAIL_FROM; headers Message-ID and
       Auto-Submitted: auto-generated.
     - SMS: off -> leave queued; log -> LogSmsSender then mark sent; live ->
       LiveSmsSender.
     - Success: status sent, sent_at, provider_message_id (the Message-ID),
       and in the same UPDATE payload = payload minus link_enc.
     - Failure: attempts + 1, last_error (the error class and a short
       message, never credentials), next_attempt_at = now + 1, 5, 15, 60,
       240 minutes, then every 12 hours; at 10 attempts status failed.
       Templates that fail to render fail at once (status failed) with the
       error.
   - The SMTP password and decrypted links are never logged; to_address is
     logged masked.
2. CLI
   - send-outbox --once: one claim-and-send round; prints sent, failed,
     cancelled, left queued.
   - send-outbox (no flag): repeats every 15 seconds until stopped with
     Ctrl+C or SIGTERM, finishing the current message before stopping.
   - run-daily-jobs [--date]: runs, in order, expire-members,
     queue-renewal-reminders, cancel-unpaid-registrations,
     cancel-stale-payments, reconcile-payments; each in its own
     transaction; one failing job is logged and the others still run; prints
     one line per job; exit code 1 if any failed.
   - Both refuse unless the database is DCAB_EXPECTED_DB.
3. Member notifications (require_user)
   GET  /api/v1/me/notifications?unread_only=&cursor=&limit= - newest first,
     cursor pagination like the audit log, limit 1..50.
   GET  /api/v1/me/notifications/unread-count
   POST /api/v1/me/notifications/{id}/read and /read-all
   GET  /api/v1/me/notification-preferences ; PUT {email_optional_enabled,
     sms_optional_enabled}. Audit member.preferences_changed.
4. Broadcasts (require_roles("admin"))
   POST /api/v1/admin/broadcasts/preview {audience} -> {count}
   POST /api/v1/admin/broadcasts {audience, title, body?, link_url?,
     also_email: bool, confirm_count}
   - audience: all_members | active_members | category:<code> |
     division:<name>.
   - confirm_count must equal the current count (409 count_changed
     otherwise), so the admin always sends to the number they saw.
   - Inserts notifications (kind general) in batches of 1,000, and when
     also_email is true queues optional emails broadcast.general with
     dedupe_key broadcast:<broadcast audit id>:<user id>.
   - At most one broadcast per 10 minutes (409 too_soon). Audit
     notification.broadcast with audience, title and count.
5. Contact (public)
   POST /api/v1/contact {name, email, phone?, subject?, message, website}
   - website is a hidden trap field: if it is not empty, answer 201 as
     normal but store the message with status spam and send nothing.
   - Limit: 5 per hour per IP using contact_messages (ip, created_at); over
     it 429 too_many_requests.
   - Stores the message (ip, user agent); queues contact.received to the
     sender (is_mandatory true); notifies admin and content_editor users.
     201 {"message": "Thank you. We will get back to you soon."}
   Staff (require_roles("admin", "content_editor")):
   GET  /api/v1/admin/contact-messages?status=&q=&page= ; GET .../{id}
   PATCH .../{id} {status?, assigned_to?, staff_note?}
   POST .../{id}/reply {message 5..5000} - queues contact.reply to the
     sender with the staff message and the original quoted; status answered,
     answered_at. Audit contact.replied.
5b. Outbox admin (require_roles("admin"))
   GET  /api/v1/admin/outbox?status=&channel=&q=&page= (to_address masked,
     payload without link_enc)
   POST /api/v1/admin/outbox/{id}/retry (failed -> queued, attempts 0)
   POST /api/v1/admin/outbox/{id}/cancel (queued or failed -> cancelled)
6. Site settings
   GET /api/v1/settings/public - public_settings_v as one object
     {key: value}; Cache-Control "public, max-age=60".
   GET /api/v1/admin/settings (require_roles("admin")) - all settings.
   PUT /api/v1/admin/settings/{key} {value} - only known keys; each key has a
     Pydantic shape: site.name, site.short_name, site.tagline (text 1..200);
     social.linkedin_url and other social.* (https URL); contact.email
     (email or ""); contact.phone (+880 number or ""); contact.address,
     contact.office_hours (text up to 300); contact.map_url (https URL or
     ""); home.member_benefits and home.portal_cards (the shapes loaded in
     DB-08, with item limits 12 and 6). Unknown key 404; wrong shape 422.
     The database's no-secret rules still apply (their error becomes 422
     code secret_not_allowed). Audit settings.changed.
   GET /api/v1/admin/settings/{key}/revisions - history, newest first.

Functional rules
- No real person receives an email from staging; live sending needs
  DCAB_ENV production.
- Each outbound message is sent at most once; retries never resend a sent
  message.
- Optional messages respect preferences; mandatory ones always go.
- One-time links exist in readable form only in memory while an email is
  being built, and are removed from the payload once sent.
- No password, key or decrypted link appears in logs or admin answers.
- Contact spam is stored as spam and never answered automatically.
- Every staff action writes an audit row.

Edge cases
- Two send-outbox processes at once: SKIP LOCKED gives each different rows.
- Server restarts mid-send: the row stays sending; after 10 minutes it is
  queued again (the mail may arrive twice in that rare case; this is
  accepted and logged).
- SMTP server down: attempts grow, waits grow, the admin sees last_error.
- A template is missing for a queued key: that message fails with
  "template missing: <key>"; the test suite prevents this for known keys.
- Broadcast count changes between preview and send: 409 count_changed.
- Settings value with the word password inside an address: 422
  secret_not_allowed (the admin rewords it).
- Contact message with a link-heavy spam body but empty trap field: stored
  as new; staff can mark it spam.

Non-functional rules
- send-outbox sends at least 20 emails per second to a fast SMTP server
  (one connection reused per batch).
- A broadcast to 10,000 members finishes in under 20 seconds.
- Plain UTF-8, LF line endings, no byte-order mark.

Tests (each inside a rolled-back transaction where the database is used;
smtplib.SMTP replaced by a fake that records messages; no network)
- templates: every template_key queued anywhere in backend/app has subject,
  text and HTML files (found by scanning the code); each renders with a
  sample payload; HTML escapes a name like <b>x</b>; a missing variable
  fails (StrictUndefined).
- sender: redirect mode sends to MAIL_REDIRECT_TO with the masked prefix;
  live mode refused at start-up in staging; off mode leaves rows queued;
  link_enc decrypted into the email and removed from the payload after
  sending; failure sets attempts and the next wait; 10th failure -> failed;
  opted-out optional email cancelled, mandatory one sent; two claims in two
  connections get different rows; stuck sending row is re-queued; logs
  contain no SMTP password and no full link.
- sample addresses: queued emails to @example.test are cancelled with
  "sample address" and the fake SMTP server receives nothing.
- sms: log mode marks sent and logs a masked number without the text.
- notifications: list, unread count, read, read-all; another user's
  notification 404; preferences update with audit.
- broadcast: preview count; wrong confirm_count 409; send creates the right
  number of notifications and, with also_email, optional emails with
  dedupe keys; second broadcast within 10 minutes 409.
- contact: normal message stored, receipt queued, staff notified; trap field
  filled -> spam, nothing queued, same 201 answer; sixth message in an hour
  429; reply queues contact.reply and sets answered; member role 403 on the
  inbox.
- settings: public endpoint shows public keys; PUT contact.phone with a bad
  number 422; unknown key 404; value with "password" 422
  secret_not_allowed; good change writes a revision and an audit row.
- daily jobs: run-daily-jobs runs all five in order; a job made to fail is
  reported and the others still run; exit code 1.
All earlier backend tests must still pass.

Acceptance criteria
- pytest passes everything; counts of notifications, notification
  preferences, outbound_messages, contact_messages, site_settings,
  site_setting_revisions and audit_logs are unchanged after the run.
- With my mail settings in .env and MAIL_MODE=redirect, send-outbox --once
  (run only after my yes) sends the queued staging emails to my test inbox
  only, each subject starting with [STAGING.

Assumptions
- BE-08 is complete.
- The SMS provider is chosen later and gets its own small step.
- Scheduling send-outbox and run-daily-jobs is done in the deployment step.
- The 10-minute re-queue may rarely send an email twice after a crash; this
  is accepted.
