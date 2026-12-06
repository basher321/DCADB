# BE-20 Website settings: admins can set everything on the site

Why: the owner asked (2026-12-04) that admin and super admin can set everything
on the website from the admin area, and that dummy content goes away. Several
parts of the site were read from settings that had no edit screen, and the two
home page pictures ("Member photo 8:9", "Portal photo") and the "Sample digital
ID" card were fixed in the code.

Scope
- api/app/services/settings_service.py  three new public site setting keys
- api/tests/test_settings.py             tests for the new keys
- web/src/app/admin/settings/page.tsx, settings-form.tsx
                                         website tabs for admins; new tabs
                                         "Home page" and "Contact and social"
- web/src/app/admin/content/content-form.tsx, pages-tab.tsx (new),
  orgs-tab.tsx (new)                     tabs "Pages" (About) and
                                         "Partner organizations"
- web/src/app/admin/settings/website-tabs.tsx (new), admin/dashboard.tsx,
  admin/content/page.tsx
- web/src/components/sections.tsx, id-card.tsx, footer.tsx, org-page.tsx
  (colour "teal" was missing), web/src/app/page.tsx, web/src/app/layout.tsx,
  web/src/app/globals.css, web/src/lib/data.ts
No database change: site_settings stores any key settings_service knows.
No new package.

Contract
- New site settings (public, admin with the site_settings permission or
  super admin; saved through settings_service.put, so audit row and revision
  in the same transaction):
  - home.member_benefits_image: uploaded media (/v1/media/<id>), an https
    address, or "" (no picture).
  - home.portal_image: same shape.
  - home.sample_id_card: {"show": bool, "name": str 0-80, "member_no":
    str 0-40, "category": str 0-80, "status": str 0-40}, extra fields
    forbidden.
- Website: a missing or empty picture setting shows no picture (the section
  is text only; the member benefits badge is shown only with a picture). No
  built-in placeholder picture remains. The sample ID card shows for signed
  out visitors only when home.sample_id_card.show is true, with its texts
  (defaults "Your name", "DCAB-2026-00001", "Your category",
  "Sample digital ID" when a text is empty). Missing setting = shown with
  the defaults (today's behaviour). Signed in members always see their own
  card.
- Footer: social links linkedin, facebook, youtube, x from the existing
  "social" setting; LinkedIn, Facebook and YouTube (@dcaban.org7) keep
  built-in defaults when unset, X shows only when set. The About page shows
  LinkedIn, Facebook and YouTube links (same setting).
- Admin Settings page:
  - super admin: Brand, Home banners, Home page, Contact and social,
    Signature, Payments, Mail, AI assistant.
  - admin (or anyone with site_settings): Brand, Home page, Contact and
    social; Home banners also needs the content permission. Signature,
    Payments, Mail and AI assistant stay super admin only.
  - Home page tab: member benefits (up to 12 rows: icon, title, text),
    badge (2 lines), member benefits picture (upload / remove), portal
    cards (up to 6: icon, title, subtitle, text, button, link), portal
    picture (upload / remove), sample ID card (show, 4 texts).
  - Contact and social tab: address, email, phone (setting "contact"),
    office hours (contact.office_hours), map embed address
    (contact.map_url), LinkedIn, Facebook, YouTube, X (setting "social").
- Admin Content page (content permission): tab "Pages" edits existing pages
  (title, summary, body Markdown, publish), tab "Partner organizations"
  edits name, icon, colour, description, facts, website and picture (no
  status button: the public page falls back to built-in text when an
  organization is not published). Both use the existing BE-08 routes.

Tests: test_settings.py - admin saves each new key and the public settings
show it; a bad picture address and an extra field in the sample card are
422; a member cannot save. Regression: the whole API suite on staging.

Addendum 2026-12-05: member numbers bar pictures
- New public site settings home.stats_total_image, home.stats_total_image_2
  (Total members has two pictures, one per figure), home.stats_student_image,
  home.stats_professional_image: uploaded media (/v1/media/<id>), an https
  address, or "" (same shape as home.member_benefits_image).
- Settings > Home page, card "Member numbers pictures": upload / remove each.
- Home page member numbers bar: a set picture shows in a round badge in place
  of that tile's built-in cartoon figures; empty = the built-in figures.
- Test: test_settings.py test_member_numbers_pictures.

Addendum 2026-12-06: two pictures for Students and Professionals
- New public site settings home.stats_student_image_2 and
  home.stats_professional_image_2 (same shape). Settings > Home page shows
  Students picture 1 and 2, Professionals picture 1 and 2; on the home page
  each picture takes the place of one of the tile's two figures (like
  Total members). Test: test_member_numbers_pictures covers the new keys.
