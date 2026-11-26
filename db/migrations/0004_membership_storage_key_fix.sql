-- DB-03 fix (specs/db/03_membership.md, Host adaptations): PostgreSQL regular
-- expressions allow at most 255 repetitions, so the {0,299} bound in 0003 fails
-- at insert time. Same rule, written as a pattern plus a length check.
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

ALTER TABLE dcab.application_documents DROP CONSTRAINT application_documents_storage_key_format;
ALTER TABLE dcab.application_documents ADD CONSTRAINT application_documents_storage_key_format
  CHECK (storage_key ~ '^[a-z0-9][a-z0-9/_.-]*$'
         AND char_length(storage_key) <= 300
         AND strpos(storage_key, '..') = 0);

ALTER TABLE dcab.members DROP CONSTRAINT members_photo_storage_key_format;
ALTER TABLE dcab.members ADD CONSTRAINT members_photo_storage_key_format
  CHECK (photo_storage_key ~ '^[a-z0-9][a-z0-9/_.-]*$'
         AND char_length(photo_storage_key) <= 300
         AND strpos(photo_storage_key, '..') = 0);
