# DB-15 Committee positions: Lifetime General Member, Advisor label; bitpfc founder

Why: the owner asked (2026-11-28) for a new position "Lifetime General Member"
in the admin committees position list, the label "Advisers" spelled "Advisor",
and the Bangladesh ICT Professional Friends Club fact "Founder president:
Saleh Mobin (as reported in 2023)" replaced by "Founder & President: Md. Feroz
Alam". Applied migrations are never edited, so one migration changes them.

Scope: db/migrations/0019_committee_positions.sql; updated expectations in
db/tests/04_committees_leadership/t04_view_order.sql and
db/tests/07_website_cms/t10_partner_organizations.sql.

Contract
- committee_members_position_valid adds lifetime_general_member (NOT VALID,
  then VALIDATED).
- dcab.committee_position_rank: ranks 1..10 unchanged;
  11 lifetime_general_member, 12 convener, 13 member.
- committee_public_v position_label: adviser -> 'Advisor',
  lifetime_general_member -> 'Lifetime General Member'; columns unchanged.
- partner_organizations bitpfc: the fact whose value is 'Saleh Mobin (as
  reported in 2023)' becomes {"label": "Founder & President", "value":
  "Md. Feroz Alam"}, keeping its place; other facts unchanged.

Tests: t04 (app) order and labels including Lifetime General Member; t10 (app)
bitpfc first fact. Regression: all folders.
