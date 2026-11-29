-- BE-13 Leadership empty position cards (specs/backend/13_leadership_placeholders.md): the setting
-- leadership.placeholder_positions holds committee position codes, and two of them
-- (general_secretary, vice_president_general_secretary) contain the word "secret". The guard from
-- 0016 still blocks password, passwd, secret, secrets, client_secret, api keys and private keys;
-- only "secretar..." (secretary, secretariat) is now allowed.
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

ALTER TABLE dcab.site_settings DROP CONSTRAINT site_settings_no_secret;
ALTER TABLE dcab.site_settings ADD CONSTRAINT site_settings_no_secret
  CHECK (value::text !~* '(password|passwd|secret(?!ar)|api[_-]?key|private[_-]?key)') NOT VALID;
ALTER TABLE dcab.site_settings VALIDATE CONSTRAINT site_settings_no_secret;
