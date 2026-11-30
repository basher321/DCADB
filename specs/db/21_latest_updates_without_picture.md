# DB-21 Latest updates without a picture

Why: the owner reported (2026-11-30) that the notice "Free Registration
Announcement 2026" does not show on the home page. It was published and is
listed under Announcements at the bottom, but Latest updates (near the top)
accepted only posts with a picture (CHECK posts_latest_needs_poster), and
the notice has none.

Scope: db/migrations/0026_latest_updates_without_picture.sql;
db/tests/07_website_cms/t05_post_checks.sql; api/tests/test_posts.py;
web/src/app/admin/content/posts-tab.tsx, web/src/components/updates.tsx (the logo is shown whole, not cropped). No API code change, no package.

Contract
1. Drop CHECK posts_latest_needs_poster: any post may be in Latest updates.
   The website already shows the DCAB logo for a post without a poster
   (toUpdates in web/src/lib/live.ts).
2. The notice with slug free-registration-announcement-2026 gets
   show_in_latest_updates = true (once; nothing else changes).
3. Admin News and notices: the "Show in Latest updates on the home page"
   box works with or without a picture (ticked by default as before); the
   hint says the DCAB logo is shown when there is no picture.

Tests: t05 (app) no longer expects the no-poster insert to fail; the other
checks stay. API test_posts: a post without a poster can be in Latest
updates. Regression: all folders and the full API suite.
