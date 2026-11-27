# DB-14 Super admin settings: LLM and signature keys (for BE-12)

Why: the owner asked (2026-11-27) for a super admin Settings page covering
logo, images, brand, signature, payment gateway and LLM integration. Payment,
mail and manual-payment keys exist (DB-10). The LLM assistant and the
certificate signature need new keys in integration_settings, whose key list
and secret list are CHECK constraints. Applied migrations are never edited,
so one additive migration widens them.

Scope: db/migrations/0018_settings_ext.sql, db/tests/14_settings_ext/t01_keys.sql.

Contract
- integration_settings_key_valid adds: llm.enabled, llm.model, llm.api_key,
  brand.signature_key, brand.signatory_name, brand.signatory_title.
- integration_settings_secret_keys: is_secret exactly for
  mail.smtp_password, sslcommerz.store_password and llm.api_key.
- Both constraints are added NOT VALID, then VALIDATED.
- Logo, favicon, share image and colours are public site_settings rows
  (brand.*), which need no database change.

Tests: t01 (app) the six keys are accepted, llm.api_key only as a secret,
an unknown key is refused. Regression: all folders.
