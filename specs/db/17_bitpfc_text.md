# DB-17 BITPFC page text

Why: the owner asked (2026-11-28) to add their welcome text for the
Bangladesh ICT Professional Friends Club to https://dcaban.org/bitpfc, stored
in the database like the rest of the page.

Scope: db/migrations/0021_bitpfc_text.sql; one more check in
db/tests/07_website_cms/t10_partner_organizations.sql; the page keeps the
text's line breaks (web/src/components/org-page.tsx).

Contract
- partner_organizations bitpfc short_text becomes the existing one-line
  description, a blank line, then the owner's text word for word (1369
  characters in all, within the 1500 limit). Only when short_text is still
  the original description; otherwise nothing changes.
- No schema change.

Tests: t10 (app) bitpfc short_text starts with the original description and
contains "Congratulations and Welcome to Bangladesh ICT Professional Friends
Club!". Regression: all folders.
