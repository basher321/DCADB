-- DB-11 Outbox payload (specs/db/11_outbox_payload.md): one-time links are never stored
-- readable. Emails that carry a link keep it encrypted in payload->>'link_enc' (Fernet, key
-- only in the API server environment); the body holds the placeholder {link}, filled in at
-- the moment of sending. is_mandatory marks account emails that must be sent even if a
-- person later opts out of notices. Applied by db/migrate.sh as dcenter_migrator.

ALTER TABLE dcab.outbound_messages
  ADD COLUMN payload jsonb NOT NULL DEFAULT '{}'::jsonb
    CONSTRAINT outbound_messages_payload_object CHECK (jsonb_typeof(payload) = 'object'),
  ADD COLUMN is_mandatory boolean NOT NULL DEFAULT false;

-- A body must never contain a raw one-time link (token= followed by the token itself).
ALTER TABLE dcab.outbound_messages
  ADD CONSTRAINT outbound_messages_no_raw_token CHECK (body !~ 'token=[A-Za-z0-9_-]{20,}') NOT VALID;
ALTER TABLE dcab.outbound_messages VALIDATE CONSTRAINT outbound_messages_no_raw_token;
