-- DB-10 Integration settings entered by the admin (specs/db/10_integration_settings.md).
-- Mail account, SSLCommerz store and manual payment details. Every value is encrypted by
-- the API (Fernet, key only in the API server environment) before it reaches the database;
-- the database never sees a plain value. Applied by db/migrate.sh as dcenter_migrator.

CREATE TABLE dcab.integration_settings (
  id               uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  key              text NOT NULL CONSTRAINT integration_settings_key_valid CHECK (key IN (
                     'mail.smtp_host', 'mail.smtp_port', 'mail.smtp_security', 'mail.smtp_username',
                     'mail.smtp_password', 'mail.from_address', 'mail.from_name',
                     'sslcommerz.mode', 'sslcommerz.store_id', 'sslcommerz.store_password',
                     'payments.bkash_number', 'payments.nagad_number', 'payments.rocket_number',
                     'payments.bank_details')),
  value_encrypted  text NOT NULL CONSTRAINT integration_settings_value_encrypted_format
                   CHECK (value_encrypted ~ '^gAAAAA[A-Za-z0-9_=-]+$' AND char_length(value_encrypted) <= 8000),
  is_secret        boolean NOT NULL,
  updated_by       uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT integration_settings_key_key UNIQUE (key),
  CONSTRAINT integration_settings_secret_keys
    CHECK (is_secret = (key IN ('mail.smtp_password', 'sslcommerz.store_password')))
);
CREATE INDEX integration_settings_updated_by_idx ON dcab.integration_settings (updated_by);
CREATE TRIGGER integration_settings_set_updated_at BEFORE UPDATE ON dcab.integration_settings
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();
CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab.integration_settings
  FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only();
CREATE TRIGGER _guard_owner_only BEFORE DELETE ON dcab.integration_settings
  FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only();
