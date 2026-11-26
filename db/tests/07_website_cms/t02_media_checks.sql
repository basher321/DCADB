-- run_as: app
-- t02: media CHECKs reject GIF, SVG, a 6 MB image, a 300 MB video, an image with a PDF mime
--      type, and an image without width and height; correct rows are accepted.
BEGIN;
DO $$
DECLARE
  ins text := 'INSERT INTO dcab.media_assets (storage_key, kind, mime_type, size_bytes, sha256, width_px, height_px,'
              ' original_filename) VALUES (%L, %L, %L, %s, %L, %s, %s, ''file'')';
  sha text := repeat('a', 64); ok boolean; s text;
BEGIN
  FOREACH s IN ARRAY ARRAY[
    format(ins, 'm/1.gif', 'image', 'image/gif', 1000, sha, 10, 10),
    format(ins, 'm/2.svg', 'image', 'image/svg+xml', 1000, sha, 10, 10),
    format(ins, 'm/3.jpg', 'image', 'image/jpeg', 6291456, sha, 10, 10),
    format(ins, 'm/4.mp4', 'video', 'video/mp4', 314572800, sha, 'NULL', 'NULL'),
    format(ins, 'm/5.pdf', 'image', 'application/pdf', 1000, sha, 10, 10),
    format(ins, 'm/6.png', 'image', 'image/png', 1000, sha, 'NULL', 'NULL'),
    format(ins, 'm/7.pdf', 'pdf', 'application/pdf', 26214401, sha, 'NULL', 'NULL')] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't02_media_checks: accepted: %', s; END IF;
  END LOOP;

  EXECUTE format(ins, 'm/ok.webp', 'image', 'image/webp', 5242880, sha, 1840, 690);
  EXECUTE format(ins, 'm/ok.mp4', 'video', 'video/mp4', 209715200, sha, 'NULL', 'NULL');
  EXECUTE format(ins, 'm/ok.pdf', 'pdf', 'application/pdf', 26214400, sha, 'NULL', 'NULL');
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t02_media_checks'; END $$;
