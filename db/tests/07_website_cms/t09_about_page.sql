-- run_as: app
-- t09: the About page exists, is published (visible in page_public_v), and its body holds the
--      exact Vision, Mission and Objective sentences from specs/db/07_website_cms.md.
DO $$
DECLARE body text; s text;
BEGIN
  SELECT body_markdown INTO body FROM dcab.page_public_v WHERE slug = 'about';
  IF body IS NULL THEN RAISE EXCEPTION 't09_about_page: no published About page'; END IF;
  FOREACH s IN ARRAY ARRAY[
    'To build a cutting-edge Infrastructure connecting datacenters across the Bangladesh to facilitate the proliferation of the digital economy in the region.',
    'Create a consolidated Bangladesh market and digital economy.',
    'To foster the growth, collaboration, and excellence of datacenter operators and technology infrastructure providers in the Bangladesh region by promoting best practices, advocating for the industry''s interests, facilitating knowledge sharing, and advancing innovation and sustainability.',
    '## Vision', '## Mission', '## Objective', '## History'] LOOP
    IF strpos(body, s) = 0 THEN RAISE EXCEPTION 't09_about_page: missing text: %', s; END IF;
  END LOOP;
  RAISE NOTICE 'OK t09_about_page';
END
$$;
