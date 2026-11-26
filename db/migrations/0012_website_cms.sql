-- DB-07 Website content (CMS) (specs/db/07_website_cms.md).
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.
-- Starting content (About page, two partner organizations) is inserted at the
-- end of this file (host adaptation: no load_reference.sh on this host).

-- 1. media_assets ------------------------------------------------------------------
CREATE TABLE dcab.media_assets (
  id                 uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  storage_key        text NOT NULL CONSTRAINT media_assets_storage_key_format
                     CHECK (storage_key ~ '^[a-z0-9][a-z0-9/_.-]*$' AND char_length(storage_key) <= 300
                            AND strpos(storage_key, '..') = 0),
  kind               text NOT NULL CONSTRAINT media_assets_kind_valid CHECK (kind IN ('image', 'video', 'pdf')),
  mime_type          text NOT NULL CONSTRAINT media_assets_mime_type_valid CHECK (mime_type IN (
                       'image/jpeg', 'image/png', 'image/webp', 'video/mp4', 'application/pdf')),
  size_bytes         bigint NOT NULL CONSTRAINT media_assets_size_positive CHECK (size_bytes > 0),
  sha256             text NOT NULL CONSTRAINT media_assets_sha256_hex CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  width_px           integer NULL CONSTRAINT media_assets_width_range CHECK (width_px BETWEEN 1 AND 10000),
  height_px          integer NULL CONSTRAINT media_assets_height_range CHECK (height_px BETWEEN 1 AND 10000),
  duration_seconds   integer NULL CONSTRAINT media_assets_duration_range CHECK (duration_seconds BETWEEN 1 AND 7200),
  original_filename  text NOT NULL CONSTRAINT media_assets_original_filename_length CHECK (char_length(original_filename) BETWEEN 1 AND 200),
  alt_text           text NULL CONSTRAINT media_assets_alt_text_length CHECK (char_length(alt_text) <= 300),
  uploaded_by        uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  status             text NOT NULL DEFAULT 'active' CONSTRAINT media_assets_status_valid CHECK (status IN ('active', 'archived')),
  created_at         timestamptz NOT NULL DEFAULT now(),
  updated_at         timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT media_assets_storage_key_key UNIQUE (storage_key),
  CONSTRAINT media_assets_kind_matches_mime CHECK (
    (kind = 'image' AND mime_type IN ('image/jpeg', 'image/png', 'image/webp'))
    OR (kind = 'video' AND mime_type = 'video/mp4')
    OR (kind = 'pdf' AND mime_type = 'application/pdf')),
  CONSTRAINT media_assets_size_limit CHECK (
    (kind = 'image' AND size_bytes <= 5242880)
    OR (kind = 'pdf' AND size_bytes <= 26214400)
    OR (kind = 'video' AND size_bytes <= 209715200)),
  CONSTRAINT media_assets_image_dimensions CHECK (kind <> 'image' OR (width_px IS NOT NULL AND height_px IS NOT NULL))
);
CREATE INDEX media_assets_kind_status_idx ON dcab.media_assets (kind, status, created_at DESC);
CREATE INDEX media_assets_uploaded_by_idx ON dcab.media_assets (uploaded_by);
CREATE TRIGGER media_assets_set_updated_at BEFORE UPDATE ON dcab.media_assets
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 2. pages -----------------------------------------------------------------------------
CREATE TABLE dcab.pages (
  id               uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  slug             text NOT NULL CONSTRAINT pages_slug_format CHECK (slug ~ '^[a-z0-9-]{2,100}$'),
  title            text NOT NULL CONSTRAINT pages_title_length CHECK (char_length(title) BETWEEN 2 AND 160),
  summary          text NULL CONSTRAINT pages_summary_length CHECK (char_length(summary) <= 300),
  body_markdown    text NOT NULL DEFAULT '' CONSTRAINT pages_body_length CHECK (char_length(body_markdown) <= 100000),
  seo_title        text NULL CONSTRAINT pages_seo_title_length CHECK (char_length(seo_title) <= 70),
  seo_description  text NULL CONSTRAINT pages_seo_description_length CHECK (char_length(seo_description) <= 160),
  status           text NOT NULL DEFAULT 'draft' CONSTRAINT pages_status_valid CHECK (status IN ('draft', 'published', 'archived')),
  published_at     timestamptz NULL,
  updated_by       uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT pages_slug_key UNIQUE (slug),
  CONSTRAINT pages_published_has_time CHECK (status = 'draft' OR published_at IS NOT NULL)
);
CREATE INDEX pages_updated_by_idx ON dcab.pages (updated_by);
CREATE TRIGGER pages_set_updated_at BEFORE UPDATE ON dcab.pages
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 3. page_revisions ------------------------------------------------------------------------
CREATE TABLE dcab.page_revisions (
  id             uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  page_id        uuid NOT NULL REFERENCES dcab.pages (id) ON DELETE RESTRICT,
  revision_no    integer NOT NULL CONSTRAINT page_revisions_revision_no_positive CHECK (revision_no >= 1),
  title          text NOT NULL,
  summary        text NULL,
  body_markdown  text NOT NULL,
  status         text NOT NULL,
  changed_by     uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at     timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT page_revisions_page_revision_key UNIQUE (page_id, revision_no)
);
CREATE INDEX page_revisions_changed_by_idx ON dcab.page_revisions (changed_by);

-- Keep the old text of a page whenever title, summary, body or status changes.
-- The UPDATE holds the page row lock, so revision numbers per page never collide.
CREATE FUNCTION dcab.pages_keep_revision() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO dcab.page_revisions (page_id, revision_no, title, summary, body_markdown, status, changed_by)
  SELECT OLD.id, COALESCE(max(r.revision_no), 0) + 1, OLD.title, OLD.summary, OLD.body_markdown, OLD.status, NEW.updated_by
  FROM dcab.page_revisions r WHERE r.page_id = OLD.id;
  RETURN NULL;
END
$$;
CREATE TRIGGER pages_keep_revision AFTER UPDATE ON dcab.pages
  FOR EACH ROW
  WHEN (OLD.title IS DISTINCT FROM NEW.title OR OLD.summary IS DISTINCT FROM NEW.summary
        OR OLD.body_markdown IS DISTINCT FROM NEW.body_markdown OR OLD.status IS DISTINCT FROM NEW.status)
  EXECUTE PROCEDURE dcab.pages_keep_revision();

CREATE FUNCTION dcab.page_revisions_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'page_revisions is append-only' USING ERRCODE = 'restrict_violation';
END
$$;
CREATE TRIGGER page_revisions_append_only BEFORE UPDATE OR DELETE ON dcab.page_revisions
  FOR EACH ROW EXECUTE PROCEDURE dcab.page_revisions_append_only();

-- 4. posts -------------------------------------------------------------------------------------
CREATE TABLE dcab.posts (
  id                      uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  slug                    text NOT NULL CONSTRAINT posts_slug_format CHECK (slug ~ '^[a-z0-9-]{2,100}$'),
  kind                    text NOT NULL CONSTRAINT posts_kind_valid CHECK (kind IN (
                            'notice', 'announcement', 'news', 'blog', 'video', 'post')),
  title                   text NOT NULL CONSTRAINT posts_title_length CHECK (char_length(title) BETWEEN 3 AND 200),
  summary                 text NULL CONSTRAINT posts_summary_length CHECK (char_length(summary) <= 400),
  body_markdown           text NOT NULL DEFAULT '' CONSTRAINT posts_body_length CHECK (char_length(body_markdown) <= 100000),
  poster_media_id         uuid NULL REFERENCES dcab.media_assets (id) ON DELETE RESTRICT,
  video_media_id          uuid NULL REFERENCES dcab.media_assets (id) ON DELETE RESTRICT,
  video_url               text NULL CONSTRAINT posts_video_url_format CHECK (video_url ~ '^https://' AND char_length(video_url) <= 500),
  link_url                text NULL CONSTRAINT posts_link_url_format
                          CHECK ((link_url ~ '^https://' OR link_url ~ '^/') AND char_length(link_url) <= 500),
  attachment_media_id     uuid NULL REFERENCES dcab.media_assets (id) ON DELETE RESTRICT,
  show_in_latest_updates  boolean NOT NULL DEFAULT false,
  is_pinned               boolean NOT NULL DEFAULT false,
  status                  text NOT NULL DEFAULT 'draft' CONSTRAINT posts_status_valid CHECK (status IN ('draft', 'published', 'archived')),
  published_at            timestamptz NULL,
  author_id               uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at              timestamptz NOT NULL DEFAULT now(),
  updated_at              timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT posts_slug_key UNIQUE (slug),
  CONSTRAINT posts_published_has_time CHECK (status = 'draft' OR published_at IS NOT NULL),
  CONSTRAINT posts_latest_needs_poster CHECK (NOT show_in_latest_updates OR poster_media_id IS NOT NULL),
  CONSTRAINT posts_one_video_source CHECK (video_media_id IS NULL OR video_url IS NULL)
);
CREATE INDEX posts_status_published_idx ON dcab.posts (status, published_at DESC);
CREATE INDEX posts_kind_status_published_idx ON dcab.posts (kind, status, published_at DESC);
CREATE INDEX posts_latest_updates_idx ON dcab.posts (show_in_latest_updates, published_at DESC) WHERE status = 'published';
CREATE INDEX posts_poster_media_id_idx ON dcab.posts (poster_media_id);
CREATE INDEX posts_video_media_id_idx ON dcab.posts (video_media_id);
CREATE INDEX posts_attachment_media_id_idx ON dcab.posts (attachment_media_id);
CREATE INDEX posts_author_id_idx ON dcab.posts (author_id);
CREATE TRIGGER posts_set_updated_at BEFORE UPDATE ON dcab.posts
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 5. hero_slides -------------------------------------------------------------------------------
CREATE TABLE dcab.hero_slides (
  id               uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  media_id         uuid NOT NULL REFERENCES dcab.media_assets (id) ON DELETE RESTRICT,
  poster_media_id  uuid NULL REFERENCES dcab.media_assets (id) ON DELETE RESTRICT,
  link_url         text NULL CONSTRAINT hero_slides_link_url_format
                   CHECK ((link_url ~ '^https://' OR link_url ~ '^/') AND char_length(link_url) <= 500),
  alt_text         text NOT NULL CONSTRAINT hero_slides_alt_text_length CHECK (char_length(alt_text) BETWEEN 2 AND 200),
  display_order    integer NOT NULL DEFAULT 100 CONSTRAINT hero_slides_display_order_positive CHECK (display_order >= 1),
  is_active        boolean NOT NULL DEFAULT true,
  starts_at        timestamptz NULL,
  ends_at          timestamptz NULL,
  updated_by       uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT hero_slides_window CHECK (ends_at > starts_at)
);
CREATE INDEX hero_slides_active_order_idx ON dcab.hero_slides (is_active, display_order);
CREATE INDEX hero_slides_media_id_idx ON dcab.hero_slides (media_id);
CREATE INDEX hero_slides_poster_media_id_idx ON dcab.hero_slides (poster_media_id);
CREATE INDEX hero_slides_updated_by_idx ON dcab.hero_slides (updated_by);
CREATE TRIGGER hero_slides_set_updated_at BEFORE UPDATE ON dcab.hero_slides
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

CREATE FUNCTION dcab.hero_media_kind() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM dcab.media_assets m
                 WHERE m.id = NEW.media_id AND m.status = 'active' AND m.kind IN ('image', 'video')) THEN
    RAISE EXCEPTION 'hero slide media must be an active image or video' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.poster_media_id IS NOT NULL
     AND NOT EXISTS (SELECT 1 FROM dcab.media_assets m
                     WHERE m.id = NEW.poster_media_id AND m.status = 'active' AND m.kind = 'image') THEN
    RAISE EXCEPTION 'hero slide poster must be an active image' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER hero_media_kind BEFORE INSERT OR UPDATE ON dcab.hero_slides
  FOR EACH ROW EXECUTE PROCEDURE dcab.hero_media_kind();

-- 6. gallery_items -----------------------------------------------------------------------------
CREATE TABLE dcab.gallery_items (
  id             uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  category       text NOT NULL CONSTRAINT gallery_items_category_valid CHECK (category IN ('photos', 'videos', 'media')),
  title          text NOT NULL CONSTRAINT gallery_items_title_length CHECK (char_length(title) BETWEEN 2 AND 160),
  media_id       uuid NOT NULL REFERENCES dcab.media_assets (id) ON DELETE RESTRICT,
  taken_on       date NULL,
  display_order  integer NOT NULL DEFAULT 100 CONSTRAINT gallery_items_display_order_positive CHECK (display_order >= 1),
  status         text NOT NULL DEFAULT 'draft' CONSTRAINT gallery_items_status_valid CHECK (status IN ('draft', 'published', 'archived')),
  published_at   timestamptz NULL,
  created_by     uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT gallery_items_published_has_time CHECK (status = 'draft' OR published_at IS NOT NULL)
);
CREATE INDEX gallery_items_status_category_idx ON dcab.gallery_items (status, category, display_order);
CREATE INDEX gallery_items_media_id_idx ON dcab.gallery_items (media_id);
CREATE INDEX gallery_items_created_by_idx ON dcab.gallery_items (created_by);
CREATE TRIGGER gallery_items_set_updated_at BEFORE UPDATE ON dcab.gallery_items
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 7. publications --------------------------------------------------------------------------------
CREATE TABLE dcab.publications (
  id              uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  slug            text NOT NULL CONSTRAINT publications_slug_format CHECK (slug ~ '^[a-z0-9-]{2,100}$'),
  kind            text NOT NULL CONSTRAINT publications_kind_valid CHECK (kind IN ('journal', 'magazine', 'report', 'other')),
  title           text NOT NULL CONSTRAINT publications_title_length CHECK (char_length(title) BETWEEN 2 AND 200),
  issue_label     text NULL CONSTRAINT publications_issue_label_length CHECK (char_length(issue_label) <= 80),
  published_on    date NULL,
  cover_media_id  uuid NULL REFERENCES dcab.media_assets (id) ON DELETE RESTRICT,
  pdf_media_id    uuid NOT NULL REFERENCES dcab.media_assets (id) ON DELETE RESTRICT,
  access          text NOT NULL DEFAULT 'public' CONSTRAINT publications_access_valid CHECK (access IN ('public', 'members_only')),
  status          text NOT NULL DEFAULT 'draft' CONSTRAINT publications_status_valid CHECK (status IN ('draft', 'published', 'archived')),
  published_at    timestamptz NULL,
  created_by      uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT publications_slug_key UNIQUE (slug),
  CONSTRAINT publications_published_has_time CHECK (status = 'draft' OR published_at IS NOT NULL)
);
CREATE INDEX publications_status_kind_idx ON dcab.publications (status, kind, published_on DESC);
CREATE INDEX publications_cover_media_id_idx ON dcab.publications (cover_media_id);
CREATE INDEX publications_pdf_media_id_idx ON dcab.publications (pdf_media_id);
CREATE INDEX publications_created_by_idx ON dcab.publications (created_by);
CREATE TRIGGER publications_set_updated_at BEFORE UPDATE ON dcab.publications
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

CREATE FUNCTION dcab.publication_pdf_kind() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF (SELECT kind FROM dcab.media_assets WHERE id = NEW.pdf_media_id) IS DISTINCT FROM 'pdf' THEN
    RAISE EXCEPTION 'publication pdf must be a pdf' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.cover_media_id IS NOT NULL
     AND (SELECT kind FROM dcab.media_assets WHERE id = NEW.cover_media_id) IS DISTINCT FROM 'image' THEN
    RAISE EXCEPTION 'publication cover must be an image' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER publication_pdf_kind BEFORE INSERT OR UPDATE ON dcab.publications
  FOR EACH ROW EXECUTE PROCEDURE dcab.publication_pdf_kind();

-- 8. partners ------------------------------------------------------------------------------------------
CREATE TABLE dcab.partners (
  id             uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  name           text NOT NULL CONSTRAINT partners_name_length CHECK (char_length(name) BETWEEN 2 AND 120),
  tier           text NOT NULL CONSTRAINT partners_tier_valid CHECK (tier IN ('sponsor', 'institutional', 'media', 'other')),
  logo_media_id  uuid NULL REFERENCES dcab.media_assets (id) ON DELETE RESTRICT,
  website_url    text NULL CONSTRAINT partners_website_url_format CHECK (website_url ~ '^https://' AND char_length(website_url) <= 500),
  display_order  integer NOT NULL DEFAULT 100 CONSTRAINT partners_display_order_positive CHECK (display_order >= 1),
  is_active      boolean NOT NULL DEFAULT true,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT partners_name_key UNIQUE (name)
);
CREATE INDEX partners_active_order_idx ON dcab.partners (is_active, display_order);
CREATE INDEX partners_logo_media_id_idx ON dcab.partners (logo_media_id);
CREATE TRIGGER partners_set_updated_at BEFORE UPDATE ON dcab.partners
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 9. partner_organizations ------------------------------------------------------------------------------
CREATE TABLE dcab.partner_organizations (
  id              uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  slug            text NOT NULL CONSTRAINT partner_organizations_slug_format CHECK (slug ~ '^[a-z0-9-]{2,100}$'),
  name            text NOT NULL CONSTRAINT partner_organizations_name_length CHECK (char_length(name) BETWEEN 2 AND 160),
  icon            text NULL CONSTRAINT partner_organizations_icon_length CHECK (char_length(icon) <= 8),
  accent          text NOT NULL DEFAULT 'navy' CONSTRAINT partner_organizations_accent_valid CHECK (accent IN ('navy', 'teal')),
  image_media_id  uuid NULL REFERENCES dcab.media_assets (id) ON DELETE RESTRICT,
  short_text      text NOT NULL CONSTRAINT partner_organizations_short_text_length CHECK (char_length(short_text) BETWEEN 10 AND 1500),
  facts           jsonb NOT NULL DEFAULT '[]'::jsonb CONSTRAINT partner_organizations_facts_array CHECK (jsonb_typeof(facts) = 'array'),
  website_url     text NULL CONSTRAINT partner_organizations_website_url_format
                  CHECK (website_url ~ '^https://' AND char_length(website_url) <= 500),
  display_order   integer NOT NULL DEFAULT 100 CONSTRAINT partner_organizations_display_order_positive CHECK (display_order >= 1),
  status          text NOT NULL DEFAULT 'draft' CONSTRAINT partner_organizations_status_valid CHECK (status IN ('draft', 'published', 'archived')),
  published_at    timestamptz NULL,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT partner_organizations_slug_key UNIQUE (slug),
  CONSTRAINT partner_organizations_published_has_time CHECK (status = 'draft' OR published_at IS NOT NULL)
);
CREATE INDEX partner_organizations_image_media_id_idx ON dcab.partner_organizations (image_media_id);
CREATE TRIGGER partner_organizations_set_updated_at BEFORE UPDATE ON dcab.partner_organizations
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- Views: what the public pages may read (only what is live now) -------------------------------------------
CREATE VIEW dcab.page_public_v AS
  SELECT slug, title, summary, body_markdown, seo_title, seo_description, published_at, updated_at
  FROM dcab.pages
  WHERE status = 'published' AND published_at <= now();

CREATE VIEW dcab.post_public_v AS
  SELECT p.id, p.slug, p.kind, p.title, p.summary, p.body_markdown,
         pm.storage_key AS poster_storage_key, pm.alt_text AS poster_alt_text,
         vm.storage_key AS video_storage_key, p.video_url, p.link_url,
         am.storage_key AS attachment_storage_key,
         p.show_in_latest_updates, p.is_pinned, p.published_at, p.updated_at
  FROM dcab.posts p
  LEFT JOIN dcab.media_assets pm ON pm.id = p.poster_media_id
  LEFT JOIN dcab.media_assets vm ON vm.id = p.video_media_id
  LEFT JOIN dcab.media_assets am ON am.id = p.attachment_media_id
  WHERE p.status = 'published' AND p.published_at <= now()
  ORDER BY p.is_pinned DESC, p.published_at DESC;

CREATE VIEW dcab.latest_updates_v AS
  SELECT * FROM dcab.post_public_v WHERE show_in_latest_updates
  ORDER BY published_at DESC;

CREATE VIEW dcab.hero_slide_public_v AS
  SELECT s.id, m.storage_key AS media_storage_key, m.kind AS media_kind,
         pm.storage_key AS poster_storage_key, s.link_url, s.alt_text, s.display_order
  FROM dcab.hero_slides s
  JOIN dcab.media_assets m ON m.id = s.media_id
  LEFT JOIN dcab.media_assets pm ON pm.id = s.poster_media_id
  WHERE s.is_active
    AND (s.starts_at IS NULL OR s.starts_at <= now())
    AND (s.ends_at IS NULL OR s.ends_at > now())
  ORDER BY s.display_order;

CREATE VIEW dcab.gallery_public_v AS
  SELECT g.id, g.category, g.title, m.storage_key AS media_storage_key, m.kind AS media_kind,
         m.alt_text, g.taken_on, g.display_order, g.published_at
  FROM dcab.gallery_items g
  JOIN dcab.media_assets m ON m.id = g.media_id
  WHERE g.status = 'published' AND g.published_at <= now();

CREATE VIEW dcab.publication_public_v AS
  SELECT p.id, p.slug, p.kind, p.title, p.issue_label, p.published_on,
         cm.storage_key AS cover_storage_key, p.access,
         CASE WHEN p.access = 'public' THEN fm.storage_key END AS pdf_storage_key,
         p.published_at
  FROM dcab.publications p
  JOIN dcab.media_assets fm ON fm.id = p.pdf_media_id
  LEFT JOIN dcab.media_assets cm ON cm.id = p.cover_media_id
  WHERE p.status = 'published' AND p.published_at <= now();

CREATE VIEW dcab.partner_public_v AS
  SELECT p.id, p.name, p.tier, m.storage_key AS logo_storage_key, p.website_url, p.display_order
  FROM dcab.partners p
  LEFT JOIN dcab.media_assets m ON m.id = p.logo_media_id
  WHERE p.is_active;

CREATE VIEW dcab.partner_organization_public_v AS
  SELECT o.id, o.slug, o.name, o.icon, o.accent, m.storage_key AS image_storage_key,
         o.short_text, o.facts, o.website_url, o.display_order
  FROM dcab.partner_organizations o
  LEFT JOIN dcab.media_assets m ON m.id = o.image_media_id
  WHERE o.status = 'published' AND o.published_at <= now();

-- Guards (CLAUDE.md, specs/db/03c_owner_guards.md) and grants ------------------------------------------------
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['media_assets', 'pages', 'page_revisions', 'posts', 'hero_slides', 'gallery_items',
                           'publications', 'partners', 'partner_organizations'] LOOP
    EXECUTE format('CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
    EXECUTE format('CREATE TRIGGER _guard_owner_only BEFORE DELETE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
  END LOOP;
END
$$;

REVOKE UPDATE ON dcab.page_revisions FROM dcenter_app;
REVOKE ALL ON FUNCTION dcab.pages_keep_revision() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.page_revisions_append_only() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.hero_media_kind() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.publication_pdf_kind() FROM PUBLIC;

-- Starting content (real content from the DCAB brief and the reference design) ---------------------------------
INSERT INTO dcab.pages (slug, title, body_markdown, status, published_at)
VALUES ('about', 'About the association',
'## Vision

To build a cutting-edge Infrastructure connecting datacenters across the Bangladesh to facilitate the proliferation of the digital economy in the region.

## Mission

Create a consolidated Bangladesh market and digital economy.

## Objective

To foster the growth, collaboration, and excellence of datacenter operators and technology infrastructure providers in the Bangladesh region by promoting best practices, advocating for the industry''s interests, facilitating knowledge sharing, and advancing innovation and sustainability.

## History

The Bangladesh Data Center Association was established to support the development of the data center sector as well as contribute to the creation of a rational regulatory framework and incentive system, to meet the needs of the sector in the country and to contribute to the sector''s reaching a position to do business in the Bangladesh region, with the aim of bringing together company representatives from the sector stakeholders in this ideal. Its aim is to make the Data Center sector a "sector", to hold public meetings on issues such as the necessary regulation and increase in public investments, and to organize domestic and international events to promote the data center sector in the Bangladesh region.
',
'published', now())
ON CONFLICT (slug) DO NOTHING;

-- Icons: U+2601 U+FE0F (cloud) and U+1F91D (handshake), written as escapes so this file stays ASCII.
INSERT INTO dcab.partner_organizations (slug, name, icon, accent, short_text, facts, display_order, status, published_at)
VALUES
  ('cab', 'Cloud Association of Bangladesh', U&'\2601\FE0F', 'navy',
   'An association for the cloud computing community of Bangladesh, bringing professionals, companies and learners together around cloud technology.',
   '[]'::jsonb, 1, 'published', now()),
  ('bitpfc', 'Bangladesh ICT Professional Friends Club', U&'\+01F91D', 'teal',
   'A professional community that brings IT and ICT professionals of Bangladesh together for networking, knowledge sharing and collaboration.',
   '[{"label": "Founder president", "value": "Saleh Mobin (as reported in 2023)"},
     {"label": "Conference", "value": "3rd IT Conference, 10 March 2023, Hotel Sarina, Banani, Dhaka"},
     {"label": "Focus", "value": "IT conferences and professional networking; supports the Smart Bangladesh 2041 vision"}]'::jsonb,
   2, 'published', now())
ON CONFLICT (slug) DO NOTHING;
