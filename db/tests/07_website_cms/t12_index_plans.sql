-- run_as: app
-- t12: home page sections, the notice list and a page by slug each use an index (enable_seqscan off).
BEGIN;
SET LOCAL enable_seqscan = off;
DO $$
DECLARE
  checks text[][] := ARRAY[
    ARRAY['hero slides', 'hero_slides_', 'SELECT * FROM dcab.hero_slide_public_v'],
    ARRAY['latest updates', 'posts_', 'SELECT * FROM dcab.latest_updates_v LIMIT 4'],
    ARRAY['notices', 'posts_', 'SELECT * FROM dcab.post_public_v WHERE kind = ''notice'' LIMIT 20'],
    ARRAY['page by slug', 'pages_', 'SELECT * FROM dcab.page_public_v WHERE slug = ''about''']];
  i int; r record; plan text;
BEGIN
  FOR i IN 1 .. array_length(checks, 1) LOOP
    plan := '';
    FOR r IN EXECUTE 'EXPLAIN ' || checks[i][3] LOOP plan := plan || r."QUERY PLAN" || E'\n'; END LOOP;
    IF plan !~ ('Index (Only )?Scan( Backward)? using ' || checks[i][2])
       AND plan !~ ('Bitmap Index Scan on ' || checks[i][2]) THEN
      RAISE EXCEPTION 't12_index_plans: % does not use an index: %', checks[i][1], plan;
    END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t12_index_plans'; END $$;
