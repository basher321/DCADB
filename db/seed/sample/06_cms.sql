-- DB-09 sample data 06: 300 media rows (sample- keys, no real files), 4 hero slides,
-- 400 posts of every kind (8 in Latest updates, 3 pinned notices, 5 scheduled), 60
-- gallery items, 12 publications (some members-only) and 12 partners. The About page and
-- the two partner organizations are not touched. Staging only. INSERT-only.

SELECT setseed(0.42);

-- Media: 1-200 images (posters 800x1000, slides 1840x690, photos 1200x800), 201-260 PDFs,
-- 261-300 videos.
INSERT INTO dcab.media_assets (storage_key, kind, mime_type, size_bytes, sha256, width_px, height_px, duration_seconds,
  original_filename, alt_text, uploaded_by, created_at)
SELECT 'sample-media/' || x.kind || '/' || g || x.ext, x.kind, x.mime,
       CASE x.kind WHEN 'image' THEN 200000 + g * 1000 WHEN 'pdf' THEN 1000000 + g * 1000 ELSE 20000000 + g * 1000 END,
       md5('sample-media-' || g) || md5('sample-' || g || '-media'),
       CASE WHEN x.kind = 'image' THEN (CASE WHEN g <= 50 THEN 800 WHEN g <= 60 THEN 1840 ELSE 1200 END) END,
       CASE WHEN x.kind = 'image' THEN (CASE WHEN g <= 50 THEN 1000 WHEN g <= 60 THEN 690 ELSE 800 END) END,
       CASE WHEN x.kind = 'video' THEN 60 + g END,
       'sample-' || g || x.ext, 'Sample image ' || g,
       (SELECT id FROM dcab.users WHERE email = 'sample.staff.editor@example.test'),
       now() - ((300 - g) || ' days')::interval
FROM generate_series(1, 300) g
CROSS JOIN LATERAL (SELECT CASE WHEN g <= 200 THEN 'image' WHEN g <= 260 THEN 'pdf' ELSE 'video' END AS kind) k
CROSS JOIN LATERAL (SELECT k.kind,
                           CASE k.kind WHEN 'image' THEN 'image/jpeg' WHEN 'pdf' THEN 'application/pdf' ELSE 'video/mp4' END AS mime,
                           CASE k.kind WHEN 'image' THEN '.jpg' WHEN 'pdf' THEN '.pdf' ELSE '.mp4' END AS ext) x;

-- Hero slides: images 51-54 (1840x690).
INSERT INTO dcab.hero_slides (media_id, alt_text, link_url, display_order, updated_by)
SELECT m.id, 'Sample banner ' || s, CASE WHEN s = 1 THEN '/membership' WHEN s = 2 THEN '/events' END, s * 10,
       (SELECT id FROM dcab.users WHERE email = 'sample.staff.editor@example.test')
FROM generate_series(1, 4) s
JOIN dcab.media_assets m ON m.storage_key = 'sample-media/image/' || (50 + s) || '.jpg';

-- Posts: 400. Posts 1-8 are in Latest updates (posters 1-8); notices 9-11 are pinned;
-- 12-16 are scheduled for the coming days; 17-24 are drafts and 25-30 archived.
INSERT INTO dcab.posts (slug, kind, title, summary, body_markdown, poster_media_id, video_url, attachment_media_id,
  show_in_latest_updates, is_pinned, status, published_at, author_id, created_at)
SELECT 'sample-post-' || p, x.kind,
       'Sample ' || x.kind || ' ' || p || ': ' ||
       (ARRAY['Membership renewal opens','New divisional committee formed','Data center standards update',
              'Training calendar published','Annual conference announced','Code of conduct revised'])[1 + p % 6],
       'Sample summary for post ' || p || '.',
       '## Sample post ' || p || E'\n\nThis is made-up text for testing the website.',
       CASE WHEN p <= 8 THEN (SELECT id FROM dcab.media_assets WHERE storage_key = 'sample-media/image/' || p || '.jpg') END,
       CASE WHEN x.kind = 'video' THEN 'https://video.example.test/sample-' || p END,
       CASE WHEN x.kind = 'notice' AND p % 2 = 0
            THEN (SELECT id FROM dcab.media_assets WHERE storage_key = 'sample-media/pdf/' || (201 + p % 60) || '.pdf') END,
       p <= 8, p BETWEEN 9 AND 11,
       CASE WHEN p BETWEEN 17 AND 24 THEN 'draft' WHEN p BETWEEN 25 AND 30 THEN 'archived' ELSE 'published' END,
       CASE WHEN p BETWEEN 17 AND 24 THEN NULL
            WHEN p BETWEEN 12 AND 16 THEN now() + ((p - 11) || ' days')::interval
            ELSE now() - ((p * 2) || ' days')::interval END,
       (SELECT id FROM dcab.users WHERE email = 'sample.staff.editor@example.test'),
       now() - ((p * 2 + 1) || ' days')::interval
FROM generate_series(1, 400) p
CROSS JOIN LATERAL (SELECT CASE WHEN p BETWEEN 9 AND 11 THEN 'notice'
                                ELSE (ARRAY['notice','announcement','news','blog','video','post'])[1 + p % 6] END AS kind) x;

-- Gallery: 60 items (photos from images 61-110, videos 261-270).
INSERT INTO dcab.gallery_items (category, title, media_id, taken_on, display_order, status, published_at, created_by)
SELECT CASE WHEN g <= 50 THEN 'photos' ELSE 'videos' END, 'Sample gallery item ' || g, m.id,
       current_date - g * 5, g, 'published', now() - ((g * 5) || ' days')::interval,
       (SELECT id FROM dcab.users WHERE email = 'sample.staff.editor@example.test')
FROM generate_series(1, 60) g
JOIN dcab.media_assets m ON m.storage_key = CASE WHEN g <= 50 THEN 'sample-media/image/' || (60 + g) || '.jpg'
                                                 ELSE 'sample-media/video/' || (210 + g) || '.mp4' END;

-- Publications: 12, every third members-only; covers from images 111-122, PDFs 241-252.
INSERT INTO dcab.publications (slug, kind, title, issue_label, published_on, cover_media_id, pdf_media_id, access,
  status, published_at, created_by)
SELECT 'sample-publication-' || q, (ARRAY['journal','magazine','report','other'])[1 + q % 4],
       'Sample ' || (ARRAY['Journal','Magazine','Report','Bulletin'])[1 + q % 4] || ' ' || q,
       'Vol. ' || (1 + q / 4) || ', Issue ' || (1 + q % 4), current_date - q * 30, cm.id, pm.id,
       CASE WHEN q % 3 = 0 THEN 'members_only' ELSE 'public' END,
       'published', now() - ((q * 30) || ' days')::interval,
       (SELECT id FROM dcab.users WHERE email = 'sample.staff.editor@example.test')
FROM generate_series(1, 12) q
JOIN dcab.media_assets cm ON cm.storage_key = 'sample-media/image/' || (110 + q) || '.jpg'
JOIN dcab.media_assets pm ON pm.storage_key = 'sample-media/pdf/' || (240 + q) || '.pdf';

-- Partners: 12 with logos (images 123-134).
INSERT INTO dcab.partners (name, tier, logo_media_id, website_url, display_order)
SELECT 'Sample Partner ' || r, (ARRAY['sponsor','institutional','media','other'])[1 + r % 4], m.id,
       'https://partner' || r || '.example.test', r
FROM generate_series(1, 12) r
JOIN dcab.media_assets m ON m.storage_key = 'sample-media/image/' || (122 + r) || '.jpg';
