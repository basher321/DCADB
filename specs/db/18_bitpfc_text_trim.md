# DB-18 BITPFC page text: remove the original description

Why: the owner asked (2026-11-28) to remove "A professional community that
brings IT and ICT professionals of Bangladesh together for networking,
knowledge sharing and collaboration." from https://dcaban.org/bitpfc.

Scope: db/migrations/0022_bitpfc_text_trim.sql; updated check in
db/tests/07_website_cms/t10_partner_organizations.sql.

Contract
- partner_organizations bitpfc short_text loses that sentence and the blank
  line after it (added by DB-17), so it starts with "Congratulations and
  Welcome to Bangladesh ICT Professional Friends Club!". Only when the text
  still starts that way; otherwise nothing changes. No schema change.

Tests: t10 (app) bitpfc short_text starts with the welcome text and no longer
contains the removed sentence. Regression: all folders.
