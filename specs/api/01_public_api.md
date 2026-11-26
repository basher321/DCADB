# BE-01 Public read API and contact form

Purpose
Serve everything the public website pages need from the database (DB-01..09),
read-only, through api.dcaban.org, plus the contact form. Replaces the demo
data in web/src/lib/data.ts once the frontend is wired (FE steps).

Scope
- api/app/public.py      router /v1/public/*
- api/app/main.py        includes the router (version 0.2.0)
- api/requirements.txt   + email-validator, pytest, httpx
- api/tests/             conftest.py, test_public.py, run_server_tests.py
- tools/test_api.py      runs the tests on the server against dcenter_staging
No database change.

Rules
- Reads only public views (member_directory_v, member_verification_v,
  leadership_v, committee_public_v, page/post/event/course/gallery/
  publication/partner views, site_settings_public_v, certificate_verification_v)
  and the active membership categories. Never returns email, phone, user ids,
  member ids, authors, uploaders or online meeting links of people.
  (site settings hold the association's own public contact details.)
- Every *storage_key field is returned with a matching *_url built from
  MEDIA_BASE_URL (default https://dcaban.org/media).
- Money stays integer poisha.
- Search terms are bound parameters; %, _ and \ are escaped (searched literally).
- Limits: page size <= 100 (gallery 200), offset <= 100000; slugs, codes,
  kinds and divisions are validated by pattern (422 otherwise).
- Contact form: name 2..120, valid email (reserved domains rejected), optional
  Bangladesh mobile normalised to +8801XXXXXXXXX, subject 2..200, message
  2..5000. Honeypot field "website": if filled, reply 201 and store nothing.
  At most 5 messages per client IP per hour (429). The IP is the connection's
  REMOTE_ADDR (set by LiteSpeed); forwarded headers are not trusted.

Endpoints (GET unless noted)
/v1/public/settings, /stats, /home (slides, latest_updates 4, notices 5,
upcoming_events 3, featured_events, stats, settings), /categories,
/directory?q&division&category&limit&offset ({total, items}),
/verify/member/{code}, /verify/certificate/{code}, /leadership, /committees,
/pages/{slug}, /posts?kind&limit&offset, /posts/{slug},
/events?when=upcoming|past|all, /events/{slug}, /courses, /courses/{slug},
/gallery?category, /publications?kind, /partners, /partner-organizations,
/partner-organizations/{slug}; POST /contact.

Tests (api/tests/test_public.py, 17) run on the server against staging sample
data inside a transaction that is always rolled back (no trace): health,
settings, home sections and privacy, categories, directory search/filters/
privacy/limits/literal wildcards, member and certificate verification,
leadership order, committees (dissolved hidden), About page and 404/422,
posts hide drafts/future/archived and pin first, events order and no
online_url, courses/gallery/publications (members-only PDF hidden)/partners,
contact form stores a normalised row, validation and honeypot, rate limit.

Acceptance: python tools/test_api.py -> 17 passed; live /v1/health ok.
