-- run_as: app
-- t03: updating a page's body twice keeps revisions 1 and 2 with the earlier texts;
--      updating only seo_title keeps none.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  editor uuid; pg uuid; got text; n int; who uuid;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash, role) VALUES ('c03@x.com', 'Content Editor', h, 'content_editor') RETURNING id INTO editor;
  INSERT INTO dcab.pages (slug, title, body_markdown) VALUES ('t03-page', 'Revision Page', 'first text') RETURNING id INTO pg;

  UPDATE dcab.pages SET seo_title = 'SEO only' WHERE id = pg;
  SELECT count(*) INTO n FROM dcab.page_revisions WHERE page_id = pg;
  IF n <> 0 THEN RAISE EXCEPTION 't03_page_revisions: seo_title change made % revisions', n; END IF;

  UPDATE dcab.pages SET body_markdown = 'second text', updated_by = editor WHERE id = pg;
  UPDATE dcab.pages SET body_markdown = 'third text', updated_by = editor WHERE id = pg;

  SELECT string_agg(revision_no || '=' || body_markdown, ',' ORDER BY revision_no) INTO got
  FROM dcab.page_revisions WHERE page_id = pg;
  IF got IS DISTINCT FROM '1=first text,2=second text' THEN
    RAISE EXCEPTION 't03_page_revisions: revisions are %', got;
  END IF;
  SELECT changed_by INTO who FROM dcab.page_revisions WHERE page_id = pg AND revision_no = 2;
  IF who IS DISTINCT FROM editor THEN RAISE EXCEPTION 't03_page_revisions: changed_by not recorded'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t03_page_revisions'; END $$;
