# BE-03 Admin settings (mail, SSLCommerz, manual payments) and email sending

Decision (2026-11-26, owner): "you can make it in setting page, admin will
provide". The mail account, SSLCommerz store and manual payment numbers are
entered by the super admin on the admin Settings page (frontend step), not by
a developer.

Scope
- api/app/settings_admin.py  /v1/admin/settings (integration settings),
  /v1/admin/settings/mail/test, /v1/admin/site-settings (website settings)
- api/app/mailer.py          SMTP sending of queued outbound_messages
- api/app/auth.py            register / forgot password send right away
                             (background task) besides queueing
- api/jobs/jobenv.py, send_mail.py (cron), create_admin.py (first admin)
- tools/deploy_api.py        APP_ENCRYPTION_KEY env; --env also writes
                             ~/.dcab_api.env (mode 600) for jobs
- tools/setup_cron.py        schedules send_mail.py every 5 minutes (idempotent)
- tools/create_admin.py      creates/promotes a super admin on live, prints a
                             one-time 24-hour setup link
- api/tests/test_settings.py (6 tests); requirements + cryptography
Database: DB-10 (0014_integration_settings).

Rules
- Integration settings: only super_admin can list or change them (admin,
  finance, editors and members get 403). Values are validated per key (SMTP
  host/port 1..65535/security ssl|starttls|none, sender email, SSLCommerz mode
  sandbox|live, store ID, +8801 mobile numbers - normalised - and bank text).
- Every value is encrypted with Fernet (AES-128-CBC + HMAC) using
  APP_ENCRYPTION_KEY, held only in the API server environment, ~/.dcab_api.env
  (mode 600) and the owner's .deploy.env. Losing the key means re-entering the
  settings, nothing else.
- The two secrets (SMTP password, SSLCommerz store password) are never
  returned by any endpoint, only is_set. Non-secret values are shown.
- Every change is audited as settings.updated with the key name only.
- "Send test email" sends to the signed-in super admin with the saved
  settings and reports the mail server's answer.
- Website settings (home page blocks, contact details, social links in
  site_settings): admin or content_editor (and super_admin).
- Mail sending: queued emails are sent right after the request that queued
  them and every 5 minutes by cron; a failed send is retried with growing
  delays (10, 20, 40, 80 minutes) and marked failed after 5 attempts. SMS
  messages stay queued until an SMS provider is chosen.
- First super admin: tools/create_admin.py <email> <name> on the server. No
  password is ever set by anyone but the person: the printed and emailed link
  opens the website's reset-password page.

Tests (6): only super_admin sees/changes integration settings; a secret is
stored encrypted, never returned, audited by key only; validation, phone
normalising and clearing; admin cannot change them; mail not configured ->
409 and the sender skips; website settings editable by content staff and
visible publicly.

Acceptance: python tools/test_api.py -> 36 passed; cron job listed by
tools/setup_cron.py --list; jobs/send_mail.py on live reports "mail not
configured" until the admin saves the mail settings.
