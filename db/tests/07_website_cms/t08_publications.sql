-- run_as: app
-- t08: a publication whose PDF is an image fails; publication_public_v gives the PDF key for a
--      public publication and NULL for a members-only one.
BEGIN;
DO $$
DECLARE
  img uuid; pdf1 uuid; pdf2 uuid; k1 text; k2 text; ok boolean;
BEGIN
  INSERT INTO dcab.media_assets (storage_key, kind, mime_type, size_bytes, sha256, width_px, height_px, original_filename)
  VALUES ('c08/cover.jpg', 'image', 'image/jpeg', 1000, repeat('a', 64), 800, 1000, 'cover.jpg') RETURNING id INTO img;
  INSERT INTO dcab.media_assets (storage_key, kind, mime_type, size_bytes, sha256, original_filename)
  VALUES ('c08/public.pdf', 'pdf', 'application/pdf', 1000, repeat('b', 64), 'public.pdf') RETURNING id INTO pdf1;
  INSERT INTO dcab.media_assets (storage_key, kind, mime_type, size_bytes, sha256, original_filename)
  VALUES ('c08/members.pdf', 'pdf', 'application/pdf', 1000, repeat('c', 64), 'members.pdf') RETURNING id INTO pdf2;

  ok := false;
  BEGIN
    INSERT INTO dcab.publications (slug, kind, title, pdf_media_id) VALUES ('t08-bad', 'journal', 'Bad Journal', img);
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't08_publications: image accepted as the PDF'; END IF;

  INSERT INTO dcab.publications (slug, kind, title, cover_media_id, pdf_media_id, access, status, published_at)
  VALUES ('t08-public', 'journal', 'Public Journal', img, pdf1, 'public', 'published', now());
  INSERT INTO dcab.publications (slug, kind, title, pdf_media_id, access, status, published_at)
  VALUES ('t08-members', 'report', 'Members Report', pdf2, 'members_only', 'published', now());

  SELECT pdf_storage_key INTO k1 FROM dcab.publication_public_v WHERE slug = 't08-public';
  SELECT pdf_storage_key INTO k2 FROM dcab.publication_public_v WHERE slug = 't08-members';
  IF k1 IS DISTINCT FROM 'c08/public.pdf' THEN RAISE EXCEPTION 't08_publications: public PDF key is %', k1; END IF;
  IF k2 IS NOT NULL THEN RAISE EXCEPTION 't08_publications: members-only PDF key exposed'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t08_publications'; END $$;
