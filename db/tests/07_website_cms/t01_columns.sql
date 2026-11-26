-- run_as: app
-- t01: the nine tables and nine public views have exactly the Contract columns.
DO $$
DECLARE missing text; extra text; tz text := 'timestamp with time zone';
  objs text[] := ARRAY['media_assets','pages','page_revisions','posts','hero_slides','gallery_items','publications',
                       'partners','partner_organizations','page_public_v','post_public_v','latest_updates_v',
                       'hero_slide_public_v','gallery_public_v','publication_public_v','partner_public_v',
                       'partner_organization_public_v'];
BEGIN
  CREATE TEMP TABLE t01_expected (table_name text, column_name text, data_type text) ON COMMIT DROP;
  INSERT INTO t01_expected VALUES
    ('media_assets','id','uuid'), ('media_assets','storage_key','text'), ('media_assets','kind','text'),
    ('media_assets','mime_type','text'), ('media_assets','size_bytes','bigint'), ('media_assets','sha256','text'),
    ('media_assets','width_px','integer'), ('media_assets','height_px','integer'),
    ('media_assets','duration_seconds','integer'), ('media_assets','original_filename','text'),
    ('media_assets','alt_text','text'), ('media_assets','uploaded_by','uuid'), ('media_assets','status','text'),
    ('media_assets','created_at',tz), ('media_assets','updated_at',tz),
    ('pages','id','uuid'), ('pages','slug','text'), ('pages','title','text'), ('pages','summary','text'),
    ('pages','body_markdown','text'), ('pages','seo_title','text'), ('pages','seo_description','text'),
    ('pages','status','text'), ('pages','published_at',tz), ('pages','updated_by','uuid'),
    ('pages','created_at',tz), ('pages','updated_at',tz),
    ('page_revisions','id','uuid'), ('page_revisions','page_id','uuid'), ('page_revisions','revision_no','integer'),
    ('page_revisions','title','text'), ('page_revisions','summary','text'), ('page_revisions','body_markdown','text'),
    ('page_revisions','status','text'), ('page_revisions','changed_by','uuid'), ('page_revisions','created_at',tz),
    ('posts','id','uuid'), ('posts','slug','text'), ('posts','kind','text'), ('posts','title','text'),
    ('posts','summary','text'), ('posts','body_markdown','text'), ('posts','poster_media_id','uuid'),
    ('posts','video_media_id','uuid'), ('posts','video_url','text'), ('posts','link_url','text'),
    ('posts','attachment_media_id','uuid'), ('posts','show_in_latest_updates','boolean'),
    ('posts','is_pinned','boolean'), ('posts','status','text'), ('posts','published_at',tz),
    ('posts','author_id','uuid'), ('posts','created_at',tz), ('posts','updated_at',tz),
    ('hero_slides','id','uuid'), ('hero_slides','media_id','uuid'), ('hero_slides','poster_media_id','uuid'),
    ('hero_slides','link_url','text'), ('hero_slides','alt_text','text'), ('hero_slides','display_order','integer'),
    ('hero_slides','is_active','boolean'), ('hero_slides','starts_at',tz), ('hero_slides','ends_at',tz),
    ('hero_slides','updated_by','uuid'), ('hero_slides','created_at',tz), ('hero_slides','updated_at',tz),
    ('gallery_items','id','uuid'), ('gallery_items','category','text'), ('gallery_items','title','text'),
    ('gallery_items','media_id','uuid'), ('gallery_items','taken_on','date'), ('gallery_items','display_order','integer'),
    ('gallery_items','status','text'), ('gallery_items','published_at',tz), ('gallery_items','created_by','uuid'),
    ('gallery_items','created_at',tz), ('gallery_items','updated_at',tz),
    ('publications','id','uuid'), ('publications','slug','text'), ('publications','kind','text'),
    ('publications','title','text'), ('publications','issue_label','text'), ('publications','published_on','date'),
    ('publications','cover_media_id','uuid'), ('publications','pdf_media_id','uuid'), ('publications','access','text'),
    ('publications','status','text'), ('publications','published_at',tz), ('publications','created_by','uuid'),
    ('publications','created_at',tz), ('publications','updated_at',tz),
    ('partners','id','uuid'), ('partners','name','text'), ('partners','tier','text'), ('partners','logo_media_id','uuid'),
    ('partners','website_url','text'), ('partners','display_order','integer'), ('partners','is_active','boolean'),
    ('partners','created_at',tz), ('partners','updated_at',tz),
    ('partner_organizations','id','uuid'), ('partner_organizations','slug','text'), ('partner_organizations','name','text'),
    ('partner_organizations','icon','text'), ('partner_organizations','accent','text'),
    ('partner_organizations','image_media_id','uuid'), ('partner_organizations','short_text','text'),
    ('partner_organizations','facts','jsonb'), ('partner_organizations','website_url','text'),
    ('partner_organizations','display_order','integer'), ('partner_organizations','status','text'),
    ('partner_organizations','published_at',tz), ('partner_organizations','created_at',tz),
    ('partner_organizations','updated_at',tz),
    ('page_public_v','slug','text'), ('page_public_v','title','text'), ('page_public_v','summary','text'),
    ('page_public_v','body_markdown','text'), ('page_public_v','seo_title','text'),
    ('page_public_v','seo_description','text'), ('page_public_v','published_at',tz), ('page_public_v','updated_at',tz),
    ('hero_slide_public_v','id','uuid'), ('hero_slide_public_v','media_storage_key','text'),
    ('hero_slide_public_v','media_kind','text'), ('hero_slide_public_v','poster_storage_key','text'),
    ('hero_slide_public_v','link_url','text'), ('hero_slide_public_v','alt_text','text'),
    ('hero_slide_public_v','display_order','integer'),
    ('gallery_public_v','id','uuid'), ('gallery_public_v','category','text'), ('gallery_public_v','title','text'),
    ('gallery_public_v','media_storage_key','text'), ('gallery_public_v','media_kind','text'),
    ('gallery_public_v','alt_text','text'), ('gallery_public_v','taken_on','date'),
    ('gallery_public_v','display_order','integer'), ('gallery_public_v','published_at',tz),
    ('publication_public_v','id','uuid'), ('publication_public_v','slug','text'), ('publication_public_v','kind','text'),
    ('publication_public_v','title','text'), ('publication_public_v','issue_label','text'),
    ('publication_public_v','published_on','date'), ('publication_public_v','cover_storage_key','text'),
    ('publication_public_v','access','text'), ('publication_public_v','pdf_storage_key','text'),
    ('publication_public_v','published_at',tz),
    ('partner_public_v','id','uuid'), ('partner_public_v','name','text'), ('partner_public_v','tier','text'),
    ('partner_public_v','logo_storage_key','text'), ('partner_public_v','website_url','text'),
    ('partner_public_v','display_order','integer'),
    ('partner_organization_public_v','id','uuid'), ('partner_organization_public_v','slug','text'),
    ('partner_organization_public_v','name','text'), ('partner_organization_public_v','icon','text'),
    ('partner_organization_public_v','accent','text'), ('partner_organization_public_v','image_storage_key','text'),
    ('partner_organization_public_v','short_text','text'), ('partner_organization_public_v','facts','jsonb'),
    ('partner_organization_public_v','website_url','text'), ('partner_organization_public_v','display_order','integer');
  -- post_public_v and latest_updates_v share these columns
  INSERT INTO t01_expected
  SELECT v, c, t FROM unnest(ARRAY['post_public_v', 'latest_updates_v']) v
  CROSS JOIN (VALUES ('id','uuid'), ('slug','text'), ('kind','text'), ('title','text'), ('summary','text'),
                     ('body_markdown','text'), ('poster_storage_key','text'), ('poster_alt_text','text'),
                     ('video_storage_key','text'), ('video_url','text'), ('link_url','text'),
                     ('attachment_storage_key','text'), ('show_in_latest_updates','boolean'),
                     ('is_pinned','boolean'), ('published_at',tz), ('updated_at',tz)) x (c, t);

  SELECT string_agg(table_name || '.' || column_name || ' ' || data_type, ', ') INTO missing
  FROM (SELECT * FROM t01_expected
        EXCEPT SELECT table_name::text, column_name::text, data_type::text FROM information_schema.columns
               WHERE table_schema = 'dcab' AND table_name = ANY (objs)) m;
  SELECT string_agg(table_name || '.' || column_name || ' ' || data_type, ', ') INTO extra
  FROM (SELECT table_name::text, column_name::text, data_type::text FROM information_schema.columns
        WHERE table_schema = 'dcab' AND table_name = ANY (objs)
        EXCEPT SELECT * FROM t01_expected) x;
  IF missing IS NOT NULL THEN RAISE EXCEPTION 't01_columns: missing or wrong type: %', missing; END IF;
  IF extra IS NOT NULL THEN RAISE EXCEPTION 't01_columns: unexpected: %', extra; END IF;
  DROP TABLE t01_expected;
  RAISE NOTICE 'OK t01_columns';
END
$$;
