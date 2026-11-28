# DB-19 CAB page text

Why: the owner asked (2026-11-28) to replace the description on
https://dcaban.org/cab with their own text.

Scope: db/migrations/0023_cab_text.sql; updated check in
db/tests/07_website_cms/t10_partner_organizations.sql.

Contract
- partner_organizations cab short_text: "An association for the cloud
  computing community of Bangladesh, bringing professionals, companies and
  learners together around cloud technology." becomes, word for word,
  "Congratulations and Welcome to Cloud Association of Bangladesh!", a blank
  line, then "The Cloud Association is a Bangladesh, nonprofit member
  organization that shall promote the development of cloud computing
  technology and related matters." Only when the text is still the original;
  otherwise nothing changes. No schema change.

Tests: t10 (app) the cab text is the new text. Regression: all folders.
