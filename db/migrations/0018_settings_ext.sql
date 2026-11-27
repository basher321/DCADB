-- DB-14 Super admin settings: LLM assistant and certificate signature keys (specs/db/14_settings_ext.md).
-- Widens the two CHECKs on integration_settings; every existing value stays valid. Applied by
-- db/migrate.sh as dcenter_migrator inside one transaction.

ALTER TABLE dcab.integration_settings DROP CONSTRAINT integration_settings_key_valid;
ALTER TABLE dcab.integration_settings ADD CONSTRAINT integration_settings_key_valid CHECK (key IN (
  'mail.smtp_host', 'mail.smtp_port', 'mail.smtp_security', 'mail.smtp_username',
  'mail.smtp_password', 'mail.from_address', 'mail.from_name',
  'sslcommerz.mode', 'sslcommerz.store_id', 'sslcommerz.store_password',
  'payments.bkash_number', 'payments.nagad_number', 'payments.rocket_number',
  'payments.bank_details',
  'llm.enabled', 'llm.model', 'llm.api_key',
  'brand.signature_key', 'brand.signatory_name', 'brand.signatory_title')) NOT VALID;
ALTER TABLE dcab.integration_settings VALIDATE CONSTRAINT integration_settings_key_valid;

ALTER TABLE dcab.integration_settings DROP CONSTRAINT integration_settings_secret_keys;
ALTER TABLE dcab.integration_settings ADD CONSTRAINT integration_settings_secret_keys
  CHECK (is_secret = (key IN ('mail.smtp_password', 'sslcommerz.store_password', 'llm.api_key'))) NOT VALID;
ALTER TABLE dcab.integration_settings VALIDATE CONSTRAINT integration_settings_secret_keys;
