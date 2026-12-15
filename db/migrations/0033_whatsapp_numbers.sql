-- DB-24 WhatsApp support numbers for the website chat (specs/backend/23_chat_whatsapp_ai.md): one more
-- integration setting key, not secret. Every existing value stays valid. Applied by db/migrate.sh as
-- dcenter_migrator inside one transaction.

ALTER TABLE dcab.integration_settings DROP CONSTRAINT integration_settings_key_valid;
ALTER TABLE dcab.integration_settings ADD CONSTRAINT integration_settings_key_valid CHECK (key IN (
  'mail.smtp_host', 'mail.smtp_port', 'mail.smtp_security', 'mail.smtp_username',
  'mail.smtp_password', 'mail.from_address', 'mail.from_name',
  'sslcommerz.mode', 'sslcommerz.store_id', 'sslcommerz.store_password',
  'payments.bkash_number', 'payments.nagad_number', 'payments.rocket_number',
  'payments.bank_details',
  'llm.enabled', 'llm.model', 'llm.api_key',
  'llm.order', 'llm.openai_api_key', 'llm.openai_model', 'llm.groq_api_key', 'llm.groq_model',
  'llm.gemini_api_key', 'llm.gemini_model',
  'brand.signature_key', 'brand.signatory_name', 'brand.signatory_title',
  'whatsapp.numbers')) NOT VALID;
ALTER TABLE dcab.integration_settings VALIDATE CONSTRAINT integration_settings_key_valid;
