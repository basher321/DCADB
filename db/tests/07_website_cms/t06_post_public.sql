-- run_as: app
-- t06: post_public_v hides a draft, an archived post and a post scheduled for tomorrow;
--      pinned posts come first (newest first); there is no author_id column.
BEGIN;
DO $$
DECLARE got text; n int; leaked text;
BEGIN
  INSERT INTO dcab.posts (slug, kind, title, status, published_at, is_pinned) VALUES
    ('t06-old-pinned', 'notice', 'Old Pinned', 'published', now() - interval '5 days', true),
    ('t06-new-pinned', 'notice', 'New Pinned', 'published', now() - interval '1 day', true),
    ('t06-plain', 'news', 'Plain News', 'published', now() - interval '1 hour', false),
    ('t06-draft', 'news', 'Draft News', 'draft', NULL, false),
    ('t06-archived', 'news', 'Archived News', 'archived', now() - interval '9 days', false),
    ('t06-tomorrow', 'news', 'Scheduled News', 'published', now() + interval '1 day', false);

  SELECT string_agg(slug, ',') INTO got
  FROM (SELECT slug FROM dcab.post_public_v WHERE slug LIKE 't06-%') s;
  IF got IS DISTINCT FROM 't06-new-pinned,t06-old-pinned,t06-plain' THEN
    RAISE EXCEPTION 't06_post_public: got %', got;
  END IF;

  SELECT string_agg(column_name::text, ', ') INTO leaked FROM information_schema.columns
  WHERE table_schema = 'dcab' AND table_name IN ('post_public_v', 'latest_updates_v')
    AND column_name IN ('author_id', 'uploaded_by');
  IF leaked IS NOT NULL THEN RAISE EXCEPTION 't06_post_public: exposes %', leaked; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t06_post_public'; END $$;
