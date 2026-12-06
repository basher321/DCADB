# BE-08 Website content, committees and leadership

Purpose
Let content staff manage every piece of public website content without a
developer (media, pages with undo, posts, hero slides, gallery, publications,
partners, partner organizations, committees and leadership) and serve it to
the public safely and quickly, using the DB-04 and DB-07 tables and the
BE-04 storage code.

Scope
Exactly these files and changes, nothing else:
- backend/requirements.txt: add markdown-it-py and nh3, pinned with ==.
- backend/app/core/markdown.py        render Markdown to safe HTML.
- backend/app/core/storage.py: add MP4 checking and HTTP Range serving
  (only these additions).
- backend/app/services/media_service.py, page_service.py, post_service.py,
  slide_service.py, gallery_service.py, publication_service.py,
  partner_service.py, committee_service.py
- backend/app/api/public_content.py, public_committees.py,
  admin_media.py, admin_content.py, admin_committees.py
- backend/app/schemas/content.py, committees.py
- backend/tests/test_markdown.py, test_media.py, test_pages.py,
  test_posts.py, test_slides_gallery.py, test_publications.py,
  test_partners.py, test_committees.py, test_public_content.py
- main.py wiring only.
No database change, no frontend, no nginx.

Contract
Roles: "content staff" = require_roles("admin", "content_editor").
Public routes: no login unless stated; rate limited 120 per minute per IP;
answer with Cache-Control "public, max-age=60" (files: see each route).
All admin changes write an audit row (action content.<thing>_<verb> or
committee.<verb>) in the same transaction.

1. Safe Markdown (app/core/markdown.py)
   - markdown-it-py (commonmark, tables on, raw HTML off) then nh3 with an
     allow-list: p, br, h2, h3, h4, strong, em, ul, ol, li, blockquote, a
     (href only https:, mailto:, tel: or /-relative; rel "noopener
     noreferrer"), img (src only /api/v1/media/... ; alt), table, thead,
     tbody, tr, th, td, code, pre, hr. Everything else is removed.
   - Public answers return body_html; admin answers also return
     body_markdown.
2. Media library
   POST /api/v1/admin/media (content staff; multipart file, alt_text?)
   - Kind by content: JPEG, PNG, WebP (opened by Pillow, re-saved without
     metadata, longest side at most 4000 px, width and height recorded);
     MP4 (bytes 4..8 are "ftyp" and the brand is an MP4 brand; size only);
     PDF (BE-04 rules). Anything else 415. Limits: image 5 MB, PDF 25 MB,
     video 200 MB (413 file_too_large), streamed to disk while counting.
   - Saved under public/media/<YYYY>/<uuid>.<ext>; media_assets row.
   GET  /api/v1/admin/media?kind=&status=&q=&page= ; PATCH {alt_text};
   POST /api/v1/admin/media/{id}/archive - answers 409 code media_in_use
     with the list of places it is used (slides, posts, gallery,
     publications, partners, partner organizations, pages via
     /api/v1/media/<id> in body text) unless ?force=true.
   GET  /api/v1/media/{id} (public) - active image or video, or a PDF that
     is not the PDF of a members_only publication; else 404. Supports HTTP
     Range requests (206 with Content-Range) for video. Cache-Control
     "public, max-age=86400", ETag from sha256, X-Content-Type-Options
     nosniff; Content-Disposition inline for images and video, attachment
     for PDF.
3. Pages
   Admin: GET /api/v1/admin/pages, POST (slug, title, ...), GET/PATCH
     /api/v1/admin/pages/{id}, POST .../publish, .../archive,
   GET  /api/v1/admin/pages/{id}/revisions (revision_no, title, status,
     changed_by name, created_at), GET .../revisions/{revision_no},
   POST .../revisions/{revision_no}/restore - copies that revision's title,
     summary, body and status back (which itself keeps the current text as a
     new revision, by the DB-07 trigger). updated_by is always the acting
     user.
   Public: GET /api/v1/pages/{slug} - page_public_v with body_html.
4. Posts
   Admin: list (kind, status, q), create, edit, publish {published_at?
     (default now; a future time schedules it)}, archive, pin/unpin. Rules
     from DB-07 (poster needed for latest updates, not both video kinds).
   Public: GET /api/v1/posts?kind=&page=&limit= (post_public_v),
     GET /api/v1/posts/{slug}, GET /api/v1/latest-updates (4 newest from
     latest_updates_v), GET /api/v1/announcements (3 newest notices and
     announcements, pinned first). Media fields come back as /api/v1/media/
     <id> URLs, never storage keys.
5. Hero slides, gallery, partners
   Admin CRUD for each; PATCH /api/v1/admin/hero-slides/order {ids: [...]}
   and the same for partners set display_order to 10, 20, 30 ... in the given
   order (every active id must be listed once, else 422).
   Public: GET /api/v1/hero-slides (hero_slide_public_v: kind, media url,
   poster url, link_url, alt_text), GET /api/v1/gallery?category=,
   GET /api/v1/partners.
6. Publications
   Admin CRUD, publish, archive. Public: GET /api/v1/publications (with
   access), GET /api/v1/publications/{slug}/pdf - public: the file;
   members_only: requires a signed-in user with an active member or any
   staff role, else 401 sign_in_required or 403 members_only;
   Cache-Control private for members_only.
7. Partner organizations
   Admin: GET list, PATCH /api/v1/admin/partner-organizations/{id} (name,
   icon, accent, image_media_id, short_text, facts [{label, value}] at most
   12, website_url, status). Public: GET /api/v1/partner-organizations/
   {slug} (cab, bitpfc).
8. Committees and leadership (content staff)
   POST /api/v1/admin/committees, PATCH .../{id}, POST .../{id}/dissolve
     {dissolved_on} (allowed even for the only active central committee;
     the leadership page then shows its empty state). DB rules give 409 code committee_exists for a second
     active central or divisional committee.
   GET  /api/v1/admin/committees?status=&kind= and .../{id} with members
     (current and former).
   POST /api/v1/admin/committees/{id}/members {full_name, position,
     serial_no?, member_no?, bio?, public_email?, public_phone?, term_start?}
     - member_no, if given, must match an existing member (links member_id;
       full_name defaults to the member's name); 409 already_on_committee
       for a second current seat.
   PATCH /api/v1/admin/committee-members/{id} - same fields.
   POST  /api/v1/admin/committee-members/{id}/photo (JPEG, PNG or WebP, 2 MB,
     re-saved square-cropped to 800 x 800 from the centre) - saved under
     public/committee-photos/<id>/<uuid>.<ext>; all five photo columns and
     photo_updated_at set together.
   POST  /api/v1/admin/committee-members/{id}/end {ended_on} - status former.
   PATCH /api/v1/admin/committees/{id}/order {position, ids: [...]} - sets
     serial_no 1, 2, 3 ... for the current members of that position.
   Public:
   GET /api/v1/leadership - leadership_v in order: full_name, position,
     position_label, bio, public_email, public_phone, photo_url
     (/api/v1/files/committee-photos/<id>?v=<photo_updated_at epoch>) or
     null, plus initials for the no-photo circle.
   GET /api/v1/committees - committee_list_v; GET /api/v1/committees/{slug}
     - the committee and its current members in rank order (same fields).
   GET /api/v1/files/committee-photos/{id} - only for a current member of an
     active committee; Cache-Control "public, max-age=31536000, immutable"
     (the ?v= changes when the photo changes); else 404.

Functional rules
- Saved and published content is visible on the public site within 60
  seconds; there is no deploy step.
- Public routes return only what the DB-07 and DB-04 public views allow, and
  never storage keys, author ids, uploader ids, member ids or created_by.
- Markdown never produces script, style, iframe, event attributes or
  javascript: links.
- Files are checked by content, stored under STORAGE_ROOT/public/..., never
  under their uploaded names, and never deleted.
- Members-only PDFs are served only to active members and staff.
- Leadership always follows position rank, then serial number, then name.
- Every admin change writes an audit row; page edits also keep revisions.

Edge cases
- Markdown with <script>, an onclick attribute, or [x](javascript:alert(1)):
  removed in body_html.
- Image link to an outside site in Markdown: removed (images only from
  /api/v1/media/).
- 250 MB video: 413. A .mp4 that is really a text file: 415.
- Video seek: Range bytes=1000-1999 returns 206 and exactly 1000 bytes.
- Archive media used by a live slide: 409 media_in_use with the slide;
  ?force=true archives it and the slide stops showing (its media is not
  active).
- Restore of revision 3 when the page is at revision 7: page text becomes
  revision 3's, and revision 8 holds what was there before.
- Reorder list missing one slide: 422.
- Committee member photo of a former member: 404 to the public.
- Two Directors with the same serial: both shown, by name.

Non-functional rules
- Public content routes answer in under 100 ms with the sample data
  (leadership under 50 ms).
- Upload of a 200 MB video does not hold more than 1 MB in memory at a time.
- Plain UTF-8, LF line endings, no byte-order mark.

Tests (each inside a rolled-back transaction; temporary STORAGE_ROOT;
content created by the test)
- markdown: the three dangerous examples are removed; headings, lists,
  tables and a /api/v1/media/ image stay; an outside image is removed.
- media: JPEG with EXIF re-saved without it and with width/height; WebP ok;
  GIF 415; fake MP4 415; real small MP4 header ok; size limits per kind;
  archive in use 409 then force; public serve 404 for archived; Range 206
  with the right bytes; PDF of a members_only publication 404 on the media
  route.
- pages: create, edit twice -> two revisions; restore revision 1 -> text
  back and a new revision; public page has body_html and no body_markdown
  or updated_by; draft page 404 publicly; member role 403 on admin routes.
- posts: schedule tomorrow hidden today; pinned first in announcements;
  latest-updates needs poster; public answers contain media URLs, not keys.
- slides and gallery: order endpoint sets 10, 20, 30; missing id 422;
  inactive and expired slides hidden.
- publications: public PDF served; members_only gives 401 to guests, 403 to
  a non-member user, 200 to an active member and to content staff.
- partners and partner organizations: CRUD, order, facts limit 12.
- committees: create central, second active central 409; add the nine
  positions out of order -> /leadership in rank order; reorder directors;
  link by member_no; second seat 409; photo upload square 800 x 800 and
  photo_url ?v= changes after a new photo; end -> former and gone from
  /leadership and photo 404; dissolve -> leadership empty.
- caching: public JSON routes send max-age=60; committee photos immutable.
- audit: one row per admin change in each area.
All earlier backend tests must still pass.

Acceptance criteria
- pytest passes everything; counts of all DB-04 and DB-07 tables,
  page_revisions and audit_logs are unchanged after the run; nothing new in
  the real STORAGE_ROOT.
- On the dev server with the sample data: /api/v1/leadership lists the
  sample leadership in your serial order; /api/v1/latest-updates returns 4
  items; /api/v1/pages/about returns your vision and mission as HTML.

Assumptions
- BE-07 is complete; STORAGE_ROOT is set.
- In production, nginx may serve public media files directly (deployment
  step); until then the backend serves them.
- Content staff are trusted to publish; there is no second approval step.

Addendum 2026-12-06: plain-body media upload
- POST /v1/admin/media/raw?alt_text=&filename= : the request body is the
  file (no multipart form). Same permission (content), checks, per-kind
  limits, storage and audit row as POST /v1/admin/media. Reason: the host's
  web firewall drops some multipart uploads; plain bodies pass. Used by
  Settings > Home page pictures.
- Test: test_media.py test_raw_upload.
