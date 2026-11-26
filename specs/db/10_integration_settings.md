# DB-10 Integration settings entered by the admin

Decision (2026-11-26, owner): the mail account, the SSLCommerz store and the
manual payment details are entered by the admin on the admin Settings page,
not by a developer. This replaces the DB-05 / DB-08 rule "no gateway or SMTP
credentials in the database" with: they may be stored only encrypted by the
API, with a key that exists only in the API server environment
(APP_ENCRYPTION_KEY) and the owner's local .deploy.env.

Scope: db/migrations/0014_integration_settings.sql,
db/tests/10_integration_settings/t01_rules.sql.

Contract: dcab.integration_settings
  key text UNIQUE, CHECK in (mail.smtp_host, mail.smtp_port,
    mail.smtp_security, mail.smtp_username, mail.smtp_password,
    mail.from_address, mail.from_name, sslcommerz.mode, sslcommerz.store_id,
    sslcommerz.store_password, payments.bkash_number, payments.nagad_number,
    payments.rocket_number, payments.bank_details)
  value_encrypted text NOT NULL, CHECK Fernet token format, <= 8000 chars
  is_secret boolean, CHECK true exactly for mail.smtp_password and
    sslcommerz.store_password
  updated_by FK users, created_at, updated_at (trigger)
  Guards: _guard_truncate, _guard_owner_only (no DELETE for the app).
A cleared setting is stored as an encrypted empty string.

Rules (enforced by the API, BE-03): only super_admin reads or changes these;
secret values are never returned (only "set"/"not set"); every change is
audited as settings.updated with the key name, never the value.

Tests: t01 unknown key, plain value, wrong is_secret rejected; one row per
key; app cannot delete. Regression: all folders (00_common/t02 checks the
guards). Note: 05_finance/t10 (no secret-like column names) still passes:
values live in value_encrypted rows, not in named columns.
