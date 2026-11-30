-- run_as: app
-- t05: post CHECKs reject both an uploaded video and a video_url, kind 'tweet', and published
--      without published_at. Since DB-21 (0026) Latest updates is allowed without a poster.
BEGIN;
DO $$
DECLARE vid uuid; ok boolean; s text;
BEGIN
  INSERT INTO dcab.media_assets (storage_key, kind, mime_type, size_bytes, sha256, original_filename)
  VALUES ('c05/v.mp4', 'video', 'video/mp4', 1000, repeat('a', 64), 'v.mp4') RETURNING id INTO vid;

  INSERT INTO dcab.posts (slug, kind, title, show_in_latest_updates) VALUES ('p-a', 'notice', 'No Poster', true);

  FOREACH s IN ARRAY ARRAY[
    format('INSERT INTO dcab.posts (slug, kind, title, video_media_id, video_url) VALUES (''p-b'', ''video'', ''Two Videos'', %L, ''https://youtu.be/x'')', vid),
    'INSERT INTO dcab.posts (slug, kind, title) VALUES (''p-c'', ''tweet'', ''Tweet Post'')',
    'INSERT INTO dcab.posts (slug, kind, title, status) VALUES (''p-d'', ''notice'', ''No Time'', ''published'')',
    'INSERT INTO dcab.posts (slug, kind, title, link_url) VALUES (''p-e'', ''news'', ''Bad Link'', ''javascript:alert(1)'')'] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't05_post_checks: accepted: %', s; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t05_post_checks'; END $$;
