# Plan: BE-08 Website content, committees and leadership (specs/backend/08_website_content.md)

Written 2026-11-26 from CLAUDE.md, specs/db/04_committees_leadership.md,
specs/db/07_website_cms.md, db/migrations/0009, 0012 and 0013 (leadership_v),
specs/backend/04 and the BE-08 spec. Host mapping as before: backend/ -> api/,
/api/v1 -> /v1 (so Markdown images are allowed from /v1/media/...), tests via
python tools/test_api.py on dcenter_staging. The existing /v1/public/* routes
(used by today's website) stay; the new routes sit beside them.

## 0. Spec vs schema (no database change)
| Spec | Here |
|---|---|
| committee_members.serial_no | position_order |
| term_start / ended_on | joined_on / left_on (status former) |
| five photo columns + photo_updated_at | photo_storage_key only; photo_url ?v= is a hash of the key (a new photo = new key = new ?v=) |
| committees status / dissolved_on | is_active = false, term_end = dissolved_on |
| committee_list_v | no such view: public committee list reads committees (is_active) with public columns only |
| second active divisional committee 409 "by DB rules" | only central is a DB unique index; divisional is checked in code under a lock |
| second current seat 409 | checked in code (same member_id, active, same committee) under a lock |
| public views give storage keys | media URLs /v1/media/<id>: the id is found by joining media_assets on the unique storage_key; keys never leave the API |
| hero_slide_public_v ignores media status | public slides additionally require the media to be active (spec: archived media stops the slide) |

## 1. Files
1. api/requirements.txt: markdown-it-py==4.3.0 (pulls mdurl), nh3==0.3.8.
2. api/app/core/markdown.py: render(md) -> safe HTML.
3. api/app/core/storage.py (additions only): save_upload options
   kinds=("image","pdf","video"), per-kind limits, allow_webp, square=N
   (centre crop for committee photos); MP4 sniff; range_response().
4. services: media_service, page_service, post_service, slide_service,
   gallery_service, publication_service, partner_service (partners +
   partner organizations), committee_service; a shared content_common
   helper (media URL lookup, DB error mapping, reorder) lives in
   media_service.
5. api: public_content.py, public_committees.py, admin_media.py,
   admin_content.py, admin_committees.py; schemas: content.py,
   committees.py.
6. tests: test_markdown, test_media, test_pages, test_posts,
   test_slides_gallery, test_publications, test_partners, test_committees,
   test_public_content; conftest: make_media fixture (SQL row + file in
   tmp storage).
7. main.py wiring; tests/smoke_staging.py --be08 (three acceptance GETs).

## 2. Packages
markdown-it-py 4.3.0 (CommonMark parser; html=False, tables on) and nh3
0.3.8 (Rust ammonia HTML sanitizer, allow-list based).

## 3. Markdown settings
MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table").
nh3.clean(html, tags={p, br, h2, h3, h4, strong, em, ul, ol, li, blockquote,
a, img, table, thead, tbody, tr, th, td, code, pre, hr},
attributes={a: {href}, img: {src, alt}}, url_schemes={https, mailto, tel},
link_rel="noopener noreferrer", strip_comments=True,
attribute_filter: a.href kept only if https:, mailto:, tel: or starts with
"/" (not "//"); img.src kept only if it starts with "/v1/media/" (an img
without src is dropped). h1 is mapped to nothing (removed tag keeps text).
Everything else (script, style, iframe, on* attributes, javascript:) is
removed.

## 4. Media
Upload streams in 64 KiB chunks to a temp file under public/media/<YYYY>/
(cap 200 MB while counting), then sniff: %PDF- -> BE-04 PDF rules (25 MB);
bytes 4..8 "ftyp" + brand in {isom, iso2, iso4, iso5, iso6, mp41, mp42,
avc1, M4V , M4A , dash, mmp4, f4v } -> video/mp4 (200 MB); else Pillow JPEG/
PNG/WEBP (5 MB, re-saved without metadata, <= 4000 px, width/height). Over the
kind limit -> 413 file_too_large (temp removed); unknown -> 415.
range_response(path, request, ...): one "bytes=a-b" / "a-" / "-n" range ->
206 with Content-Range and exactly the requested bytes read in chunks;
invalid -> 416; no Range -> 200 FileResponse with Accept-Ranges bytes.

## 5. Routes (admin: content staff = admin, content_editor; super_admin passes)
Every admin write: one statement set + one audit row (content.<thing>_<verb>
or committee.<verb>) + commit. CHECK violations -> 422 validation_error with
the constraint name; trigger 'check_violation' messages (hero media,
publication pdf) -> 422 with the message; unique slug -> 409 slug_taken.
Public JSON: rate limit 120/min/IP, Cache-Control public, max-age=60.
- Media: POST upload (201), GET list, PATCH alt_text, POST archive
  (409 media_in_use {uses:[...]}, ?force=true), GET /v1/media/{id} (public,
  86400, ETag sha256, Range for video, inline/attachment).
- Pages: list, create, get (with body_markdown), patch (updated_by = actor;
  DB trigger keeps the old text), publish, archive, revisions list/one,
  restore (copies title/summary/body/status back; published_at kept or set).
  Public GET /v1/pages/{slug} from page_public_v + body_html.
- Posts: list/create/patch/publish {published_at?}/archive/pin/unpin.
  Public /v1/posts, /v1/posts/{slug}, /v1/latest-updates (4),
  /v1/announcements (notice + announcement, pinned first, 3).
- Hero slides, gallery, partners: list/create/patch; PATCH .../order
  {ids} for slides and partners (every active id once, else 422) ->
  display_order 10, 20, 30...
- Publications: list/create/patch/publish/archive; public list and
  /v1/publications/{slug}/pdf (members_only: 401 / 403 / file, private cache).
- Partner organizations: list, patch (facts <= 12 {label, value}); public
  /v1/partner-organizations/{slug}.
- Committees: create (unique central -> 409 committee_exists; divisional
  checked), patch, dissolve, list, detail with members; members add (member_no
  link, already_on_committee), patch, photo (square 800), end, order.
  Public /v1/leadership (leadership_v + initials + photo_url),
  /v1/committees, /v1/committees/{slug}, /v1/files/committee-photos/{id}
  (committee_public_v only; immutable cache).

## 6. Commands later
1. python tools/deploy_api.py --pip (owner's yes; markdown-it-py, mdurl,
   nh3 into the app's virtualenv); 2. python tools/test_api.py on staging,
   counts before/after, staging files folder listing; 3. smoke_staging.py
   --be08 (read-only); 4. git commit.

## 7. Coverage
Functional rules: 60 s public cache, no deploy; public answers built from
the public views with keys and ids removed (media URLs by id); Markdown
allow-list; files sniffed, uuid names, under public/, never deleted;
members-only PDFs need an active member or staff; leadership order from
leadership_v (rank, position_order, name); audit every admin write,
page revisions by the DB trigger.
Edge cases: all nine handled in sections 3-5 (script/onclick/javascript,
outside image, 250 MB 413 / fake mp4 415, Range 206 1000 bytes, archive in
use + force, restore revision numbering by the trigger, reorder missing id
422, former member photo 404, same serial by name).
Tests: one file per spec group. Acceptance: commands 2-3.

## 8. Review (2026-11-26)
Checked: no script or javascript: in body_html (nh3 allow-list +
attribute filter); public answers never carry storage keys, author/
uploader/member/created_by ids (explicit field lists); members-only PDFs:
the public media route refuses any PDF used by a members_only publication
and the publication route checks member/staff; files only under
STORAGE_ROOT/public with uuid names; nothing deleted; every admin write
audited; public JSON max-age=60 (files 86400 / immutable as the spec says);
only the two spec packages (+ mdurl, their own dependency); outside-Scope:
smoke script and conftest fixture; tests use tmp_path and rollback.
Gap fixed: hero_slide_public_v does not check media status, so the public
route adds it (archived media hides the slide, as the spec requires).
Note: LiteSpeed on this host may cap request bodies below 200 MB; a real
200 MB upload is checked in the deployment step.
