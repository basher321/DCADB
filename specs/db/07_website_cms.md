# DB-07 Website content (CMS)

Host adaptations (added 2026-11-26; these override the text below)
- Files: the migration is db/migrations/0012_website_cms.sql (0001-0011 were
  already used); tests stay in db/tests/07_website_cms.
- No db/seed/reference folder or load_reference.sh on this host (decided for
  DB-03b): the starting content (About page, cab, bitpfc) is inserted at the
  end of 0012 with ON CONFLICT (slug) DO NOTHING. Migrations run once, so the
  admin's later edits are never overwritten.
- The emoji icons are written as U&'' escapes so the migration file stays
  plain ASCII (the runner reads files as ASCII). The database is UTF8.
- The partner organization text is taken word for word from the ORG entries
  in Data-Center-Association-Bangladesh.html (the repository's reference
  design; there is no design/reference.html), as also used in
  web/src/lib/data.ts.
- The About text uses a plain ASCII apostrophe in "industry's" and
  "sector's", as written in this spec.
- storage_key rule as fixed in 0004 (pattern plus length <= 300, no '..').
- Every table gets _guard_truncate and _guard_owner_only (cPanel re-grants;
  specs/db/03c_owner_guards.md). page_revisions also has an append-only
  trigger, because REVOKE UPDATE alone does not last on this host; t04
  accepts insufficient_privilege or 'page_revisions is append-only'.
- page_public_v, gallery_public_v, publication_public_v and
  partner_organization_public_v also require published_at <= now(), like
  post_public_v ("only what is live now").
- View columns (t01 checks these exactly):
  page_public_v: slug, title, summary, body_markdown, seo_title,
    seo_description, published_at, updated_at.
  post_public_v / latest_updates_v: id, slug, kind, title, summary,
    body_markdown, poster_storage_key, poster_alt_text, video_storage_key,
    video_url, link_url, attachment_storage_key, show_in_latest_updates,
    is_pinned, published_at, updated_at.
  hero_slide_public_v: id, media_storage_key, media_kind,
    poster_storage_key, link_url, alt_text, display_order.
  gallery_public_v: id, category, title, media_storage_key, media_kind,
    alt_text, taken_on, display_order, published_at.
  publication_public_v: id, slug, kind, title, issue_label, published_on,
    cover_storage_key, access, pdf_storage_key, published_at.
  partner_public_v: id, name, tier, logo_storage_key, website_url,
    display_order.
  partner_organization_public_v: id, slug, name, icon, accent,
    image_storage_key, short_text, facts, website_url, display_order.
  That is nine views (the list below numbers eight plus #17).
- t09 checks the About sentences against the text in this spec (CLAUDE.md
  here holds project conventions, not the About text).
- Acceptance uses the folders that exist here: 00_common (2),
  01_foundation (6), 02_users_auth_audit (9), 03_membership (12),
  03b_membership_ext (12), 04_committees_leadership (8), 05_finance (13),
  06_events_training (14), 07_website_cms (12). The dry run shows 0001-0011
  applied and 0012 pending.

Purpose
Store all public website content that the admin edits without a developer:
uploaded media, pages with revision history, notices, news and latest updates,
hero slides, gallery, publications, partners and partner organization pages,
so the backend can build the admin Website CMS module and the public pages,
and every published change appears on the live site straight away.

Scope
Exactly these files, nothing else:
- db/migrations/0007_website_cms.sql          nine tables, triggers, eight
                                              views, indexes, grants.
- db/seed/reference/0007_cms_starting_content.sql  About page and the two
                                              partner organizations (real
                                              content, not sample data).
- db/tests/07_website_cms/t01..t12.sql        twelve SQL tests.
No change to any earlier migration, test or script. No sample posts, slides,
gallery items, publications or partners. No file contents in the database.
No raw HTML stored for display: bodies are Markdown, which the backend
renders and cleans.

Contract
All objects live in schema dcab, owned by dcab_migrator, and follow CLAUDE.md
(uuid id, created_at, updated_at with dcab.set_updated_at()). The storage_key
and sha256 rules are the same as in DB-03. A "slug" is text matching
'^[a-z0-9-]{2,100}$'. A "url" is text matching '^https://' with length
<= 500. Content status everywhere is CHECK in (draft, published, archived),
with CHECK (status = 'draft' OR published_at IS NOT NULL).

1. media_assets  (every uploaded image, video or PDF)
   id                uuid PK
   storage_key       text NOT NULL UNIQUE, storage_key rule
   kind              text NOT NULL, CHECK in (image, video, pdf)
   mime_type         text NOT NULL, CHECK in (image/jpeg, image/png,
                     image/webp, video/mp4, application/pdf)
   size_bytes        bigint NOT NULL, CHECK > 0
   sha256            text NOT NULL, sha256 rule
   width_px          integer NULL, CHECK 1..10000
   height_px         integer NULL, CHECK 1..10000
   duration_seconds  integer NULL, CHECK 1..7200
   original_filename text NOT NULL, CHECK length 1..200
   alt_text          text NULL, CHECK length <= 300
   uploaded_by       uuid NULL FK users(id), indexed
   status            text NOT NULL DEFAULT 'active', CHECK in (active,
                     archived)
   created_at, updated_at (trigger)
   CHECK kind matches mime_type (image/* for image, video/mp4 for video,
         application/pdf for pdf)
   CHECK size limits: image <= 5 MB (5242880), pdf <= 25 MB (26214400),
         video <= 200 MB (209715200)
   CHECK (kind <> 'image' OR (width_px IS NOT NULL AND height_px IS NOT
         NULL))
   Index: (kind, status, created_at DESC).

2. pages
   id               uuid PK
   slug             text NOT NULL UNIQUE, slug rule
   title            text NOT NULL, CHECK length 2..160
   summary          text NULL, CHECK length <= 300
   body_markdown    text NOT NULL DEFAULT '', CHECK length <= 100000
   seo_title        text NULL, CHECK length <= 70
   seo_description  text NULL, CHECK length <= 160
   status, published_at
   updated_by       uuid NULL FK users(id), indexed
   created_at, updated_at (trigger)

3. page_revisions  (a copy of the page before each change)
   id             uuid PK
   page_id        uuid NOT NULL FK pages(id), indexed
   revision_no    integer NOT NULL, CHECK >= 1
   title          text NOT NULL
   summary        text NULL
   body_markdown  text NOT NULL
   status         text NOT NULL
   changed_by     uuid NULL FK users(id), indexed
   created_at
   UNIQUE (page_id, revision_no)
   Trigger pages_keep_revision AFTER UPDATE ON pages: when title, summary,
   body_markdown or status changed, insert the OLD values as the next
   revision_no, with changed_by = NEW.updated_by.

4. posts  (notices, announcements, news, blogs, videos, posts)
   id                      uuid PK
   slug                    text NOT NULL UNIQUE, slug rule
   kind                    text NOT NULL, CHECK in (notice, announcement,
                           news, blog, video, post)
   title                   text NOT NULL, CHECK length 3..200
   summary                 text NULL, CHECK length <= 400
   body_markdown           text NOT NULL DEFAULT '', CHECK length <= 100000
   poster_media_id         uuid NULL FK media_assets(id), indexed (4:5
                           poster for Latest updates)
   video_media_id          uuid NULL FK media_assets(id), indexed
   video_url               text NULL, url rule (for example YouTube)
   link_url                text NULL, CHECK starts with 'https://' or '/'
   attachment_media_id     uuid NULL FK media_assets(id), indexed (PDF of a
                           notice)
   show_in_latest_updates  boolean NOT NULL DEFAULT false
   is_pinned               boolean NOT NULL DEFAULT false
   status, published_at    (published_at may be in the future: the post
                           appears at that time)
   author_id               uuid NULL FK users(id), indexed
   created_at, updated_at (trigger)
   CHECK (NOT show_in_latest_updates OR poster_media_id IS NOT NULL)
   CHECK (video_media_id IS NULL OR video_url IS NULL)
   Indexes: (status, published_at DESC), (kind, status, published_at DESC),
   (show_in_latest_updates, published_at DESC) WHERE status = 'published'.

5. hero_slides
   id               uuid PK
   media_id         uuid NOT NULL FK media_assets(id), indexed (image or
                    video)
   poster_media_id  uuid NULL FK media_assets(id), indexed (for a video)
   link_url         text NULL, CHECK starts with 'https://' or '/'
   alt_text         text NOT NULL, CHECK length 2..200
   display_order    integer NOT NULL DEFAULT 100, CHECK >= 1
   is_active        boolean NOT NULL DEFAULT true
   starts_at        timestamptz NULL
   ends_at          timestamptz NULL, CHECK ends_at > starts_at
   updated_by       uuid NULL FK users(id), indexed
   created_at, updated_at (trigger)
   Trigger hero_media_kind BEFORE INSERT OR UPDATE: media_id must be an
   active image or video; poster_media_id, if set, an active image.
   Index: (is_active, display_order).

6. gallery_items
   id             uuid PK
   category       text NOT NULL, CHECK in (photos, videos, media)
   title          text NOT NULL, CHECK length 2..160
   media_id       uuid NOT NULL FK media_assets(id), indexed
   taken_on       date NULL
   display_order  integer NOT NULL DEFAULT 100, CHECK >= 1
   status, published_at
   created_by     uuid NULL FK users(id), indexed
   created_at, updated_at (trigger)
   Index: (status, category, display_order).

7. publications
   id               uuid PK
   slug             text NOT NULL UNIQUE, slug rule
   kind             text NOT NULL, CHECK in (journal, magazine, report,
                    other)
   title            text NOT NULL, CHECK length 2..200
   issue_label      text NULL, CHECK length <= 80 (for example "Vol. 24,
                    Issue 2")
   published_on     date NULL
   cover_media_id   uuid NULL FK media_assets(id), indexed
   pdf_media_id     uuid NOT NULL FK media_assets(id), indexed
   access           text NOT NULL DEFAULT 'public', CHECK in (public,
                    members_only)
   status, published_at
   created_by       uuid NULL FK users(id), indexed
   created_at, updated_at (trigger)
   Trigger publication_pdf_kind: pdf_media_id must be a pdf; cover_media_id,
   if set, an image.
   Index: (status, kind, published_on DESC).

8. partners  (sponsors and institutional partners)
   id             uuid PK
   name           text NOT NULL UNIQUE, CHECK length 2..120
   tier           text NOT NULL, CHECK in (sponsor, institutional, media,
                  other)
   logo_media_id  uuid NULL FK media_assets(id), indexed
   website_url    text NULL, url rule
   display_order  integer NOT NULL DEFAULT 100, CHECK >= 1
   is_active      boolean NOT NULL DEFAULT true
   created_at, updated_at (trigger)
   Index: (is_active, display_order).

9. partner_organizations  (pages such as /cab and /bitpfc)
   id              uuid PK
   slug            text NOT NULL UNIQUE, slug rule
   name            text NOT NULL, CHECK length 2..160
   icon            text NULL, CHECK length <= 8 (an emoji, as in the design)
   accent          text NOT NULL DEFAULT 'navy', CHECK in (navy, teal)
   image_media_id  uuid NULL FK media_assets(id), indexed
   short_text      text NOT NULL, CHECK length 10..1500
   facts           jsonb NOT NULL DEFAULT '[]', CHECK jsonb_typeof =
                   'array' (each item {"label": text, "value": text})
   website_url     text NULL, url rule
   display_order   integer NOT NULL DEFAULT 100, CHECK >= 1
   status, published_at
   created_at, updated_at (trigger)

Views (public pages read only these; each shows only what is live now)
10. page_public_v           published pages: slug, title, summary,
                            body_markdown, seo_title, seo_description,
                            published_at, updated_at.
11. post_public_v           published posts with published_at <= now();
                            joins poster, video and attachment storage keys
                            and alt text; never author_id. Ordered is_pinned
                            first, then published_at DESC.
12. latest_updates_v        post_public_v rows with show_in_latest_updates.
13. hero_slide_public_v     active slides inside their date window, with
                            media and poster keys, kind and alt text, ordered
                            by display_order.
14. gallery_public_v        published gallery items with media key and kind.
15. publication_public_v    published publications; pdf_storage_key only
                            when access is public (NULL otherwise, so the
                            backend serves members-only PDFs after login).
16. partner_public_v        active partners with logo key, and published
                            partner organizations are in
                            partner_organization_public_v (17) with image
                            key and facts.

Grants
- Default privileges give dcab_app SELECT, INSERT, UPDATE. No DELETE on any
  table in this step.
- REVOKE UPDATE ON page_revisions FROM dcab_app (revisions are written only
  by the trigger and never changed).
- dcab_app has SELECT on all views.

Starting content (db/seed/reference/0007_cms_starting_content.sql)
INSERT ... ON CONFLICT (slug) DO NOTHING, so it never overwrites the admin's
later edits:
- page about, status published, title "About the association", body with
  four headings and this text word for word:
  Vision: To build a cutting-edge Infrastructure connecting datacenters
  across the Bangladesh to facilitate the proliferation of the digital
  economy in the region.
  Mission: Create a consolidated Bangladesh market and digital economy.
  Objective: To foster the growth, collaboration, and excellence of
  datacenter operators and technology infrastructure providers in the
  Bangladesh region by promoting best practices, advocating for the
  industry's interests, facilitating knowledge sharing, and advancing
  innovation and sustainability.
  History: The Bangladesh Data Center Association was established to
  support the development of the data center sector as well as contribute to
  the creation of a rational regulatory framework and incentive system, to
  meet the needs of the sector in the country and to contribute to the
  sector's reaching a position to do business in the Bangladesh region, with
  the aim of bringing together company representatives from the sector
  stakeholders in this ideal. Its aim is to make the Data Center sector a
  "sector", to hold public meetings on issues such as the necessary
  regulation and increase in public investments, and to organize domestic
  and international events to promote the data center sector in the
  Bangladesh region.
- partner organization cab: name, icon, accent navy and short_text taken
  word for word from the Cloud Association of Bangladesh entry in
  design/reference.html; facts empty; published.
- partner organization bitpfc: name, icon, accent teal, short_text and the
  three facts taken word for word from the Bangladesh ICT Professional
  Friends Club entry in design/reference.html; published.

Functional rules
- What is published is live straight away; there is no separate deploy. A
  post with a future published_at appears at that time.
- Nothing in this step is deleted: content is archived, media is archived.
- Every change to a page's text keeps the old version in page_revisions,
  automatically, so the admin can restore it.
- A post shown in Latest updates must have a poster.
- Members-only publications never expose their PDF key through a public view.
- The public views never show who wrote or uploaded something.
- Bodies are Markdown text; the backend renders it and removes unsafe HTML
  before showing it.
- Media is checked by type and size in the database as a backstop; the
  backend checks the real file contents on upload.

Edge cases
- Uploading a 6 MB image, a 300 MB video, a GIF or an SVG: rejected.
- Hero slide pointing at a PDF, or at an archived image: rejected by trigger.
- Hero slide whose ends_at has passed: hidden from the public view, kept in
  the admin list.
- Two pinned notices: both shown first, newest first.
- Post with both an uploaded video and a video_url: rejected.
- The reference seed run again after the admin edited About: nothing
  changes.
- Archiving a media item that a live slide or post still uses: allowed by
  the database; the backend warns the admin first.

Non-functional rules
- Additive only; earlier migrations unchanged.
- Applied only by db/migrate.sh, with backup, one transaction, 5s lock and
  60s statement timeouts.
- Fast with 20,000 media items, 5,000 posts, 200 pages with 10,000
  revisions, 5,000 gallery items: home page sections (slides, latest
  updates, announcements), the news list by kind, and a page by slug each use
  an index.
- Plain ASCII in SQL except the emoji icons and quoted text in the reference
  seed, which are UTF-8. LF line endings, no byte-order mark.

Tests (db/tests/07_website_cms)
First line "-- run_as: app" or "-- run_as: migrator". Each prints OK and its
name when it passes, raises an error naming the test when it fails, and wraps
every write in BEGIN ... ROLLBACK.
- t01 (app)  the nine tables and eight views exist with exactly the columns
             in the Contract.
- t02 (app)  media CHECKs reject: image/gif, image/svg+xml, a 6 MB image, a
             300 MB video, kind image with mime application/pdf, an image
             without width and height.
- t03 (app)  updating a page's body twice creates revisions 1 and 2 holding
             the earlier texts; updating only seo_title creates none.
- t04 (app)  dcab_app cannot UPDATE page_revisions.
- t05 (app)  post CHECKs reject: show_in_latest_updates without poster, both
             video_media_id and video_url, kind 'tweet', published without
             published_at.
- t06 (app)  post_public_v hides a draft, an archived post and a post with
             published_at tomorrow; pinned posts come first; there is no
             author_id column.
- t07 (app)  hero slide with a PDF media fails; with an archived image fails;
             hero_slide_public_v hides an inactive slide and one whose ends_at
             passed, and orders by display_order.
- t08 (app)  publication with an image as pdf_media_id fails;
             publication_public_v gives pdf_storage_key for a public one and
             NULL for a members_only one.
- t09 (app)  the About page exists, is published, and its body contains the
             exact Vision, Mission and Objective sentences from CLAUDE.md.
- t10 (app)  partner organizations cab and bitpfc exist and bitpfc has three
             facts.
- t11 (app)  dcab_app gets insufficient_privilege on DELETE from each of the
             nine tables.
- t12 (app)  with enable_seqscan off, EXPLAIN of: hero_slide_public_v,
             latest_updates_v LIMIT 4, post_public_v WHERE kind = 'notice'
             LIMIT 20, page_public_v WHERE slug = 'about' - each plan uses an
             index.
Regression: all earlier test folders must still pass.

Acceptance criteria
- bash db/migrate.sh --dry-run shows 0001 to 0006 applied, 0007 pending, and
  changes nothing.
- bash db/migrate.sh writes a backup and applies 0007. A second run applies
  nothing.
- bash db/seed/load_reference.sh loads the About page and the two partner
  organizations; a second run changes nothing; the four membership
  categories are untouched.
- All test folders pass: 00_common (1), 01_foundation (6),
  02_users_auth_audit (9), 03_membership (12), 04_committees_leadership (10),
  05_finance (14), 06_events_training (14), 07_website_cms (12).
- After the tests: 1 page, 2 partner organizations, 0 posts, 0 slides, 0
  gallery items, 0 publications, 0 partners, 0 media.

Assumptions
- DB-01 to DB-06 are applied and committed; load_reference.sh from DB-03
  runs every file in db/seed/reference in order.
- Files are stored by the backend on the server disk or object storage; only
  keys are here.
- Bengali text in content is stored as UTF-8 and works without changes.
- Home page blocks (member benefits, our portal) and contact details come in
  DB-08 as site settings.
