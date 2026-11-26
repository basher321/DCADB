-- run_as: app
-- t07: a hero slide pointing at a PDF or an archived image fails; hero_slide_public_v hides an
--      inactive slide and one whose ends_at has passed, and orders by display_order.
BEGIN;
DO $$
DECLARE
  ins text := 'INSERT INTO dcab.media_assets (storage_key, kind, mime_type, size_bytes, sha256, width_px, height_px,'
              ' original_filename, status) VALUES (%L, %L, %L, 1000, %L, %s, %s, ''f'', %L) RETURNING id';
  img1 uuid; img2 uuid; pdf uuid; old uuid; got text; ok boolean; m uuid;
BEGIN
  EXECUTE format(ins, 'c07/1.jpg', 'image', 'image/jpeg', repeat('a', 64), 1840, 690, 'active') INTO img1;
  EXECUTE format(ins, 'c07/2.jpg', 'image', 'image/jpeg', repeat('b', 64), 1840, 690, 'active') INTO img2;
  EXECUTE format(ins, 'c07/3.pdf', 'pdf', 'application/pdf', repeat('c', 64), 'NULL', 'NULL', 'active') INTO pdf;
  EXECUTE format(ins, 'c07/4.jpg', 'image', 'image/jpeg', repeat('d', 64), 1840, 690, 'archived') INTO old;

  FOREACH m IN ARRAY ARRAY[pdf, old] LOOP
    ok := false;
    BEGIN
      INSERT INTO dcab.hero_slides (media_id, alt_text) VALUES (m, 'Bad slide');
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't07_hero_slides: slide accepted with media %', m; END IF;
  END LOOP;

  INSERT INTO dcab.hero_slides (media_id, alt_text, display_order) VALUES (img2, 'Second', 20);
  INSERT INTO dcab.hero_slides (media_id, alt_text, display_order) VALUES (img1, 'First', 10);
  INSERT INTO dcab.hero_slides (media_id, alt_text, display_order, is_active) VALUES (img1, 'Inactive', 5, false);
  INSERT INTO dcab.hero_slides (media_id, alt_text, display_order, starts_at, ends_at)
  VALUES (img1, 'Expired', 1, now() - interval '10 days', now() - interval '1 day');
  INSERT INTO dcab.hero_slides (media_id, alt_text, display_order, starts_at)
  VALUES (img1, 'Future', 2, now() + interval '1 day');

  -- only this test's slides (media keys c07/...); other slides may exist (DB-09 sample data)
  SELECT string_agg(alt_text, ',') INTO got
  FROM (SELECT alt_text FROM dcab.hero_slide_public_v WHERE media_storage_key LIKE 'c07/%') s;
  IF got IS DISTINCT FROM 'First,Second' THEN RAISE EXCEPTION 't07_hero_slides: public slides are %', got; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t07_hero_slides'; END $$;
