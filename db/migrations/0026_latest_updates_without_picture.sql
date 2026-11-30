-- DB-21 Latest updates without a picture (specs/db/21_latest_updates_without_picture.md).
-- The owner's notice (2026-11-30) has no picture, so it could not be shown in Latest updates on the
-- home page. A post without a poster may now be shown there; the website uses the DCAB logo.
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

ALTER TABLE dcab.posts DROP CONSTRAINT posts_latest_needs_poster;

-- The owner's notice was saved while the form could not tick "Show in Latest updates"; tick it now.
UPDATE dcab.posts SET show_in_latest_updates = true
 WHERE slug = 'free-registration-announcement-2026' AND NOT show_in_latest_updates;
