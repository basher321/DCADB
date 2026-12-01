-- DB-23 fix (specs/backend/17_chat.md): the chat_attachments storage key check used a regular
-- expression repeat count above PostgreSQL's limit of 255, so every insert failed. Same rule,
-- written with a length check instead. Additive; run by db/migrate.sh in one transaction.
ALTER TABLE dcab.chat_attachments DROP CONSTRAINT chat_attachments_storage_key_format;
ALTER TABLE dcab.chat_attachments ADD CONSTRAINT chat_attachments_storage_key_format
  CHECK (storage_key ~ '^private/chat/[a-z0-9][a-z0-9/_.-]*$' AND char_length(storage_key) <= 300
         AND strpos(storage_key, '..') = 0);
