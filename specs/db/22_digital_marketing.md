# DB-22 Committee position: Digital Marketing

Why: the owner asked (2026-12-03) for a "Digital Marketing" position on the
Leadership page, between Founding Members and Lifetime General Members.
Applied migrations are never edited, so one migration adds it.

Scope: db/migrations/0031_digital_marketing.sql; updated expectation in
db/tests/04_committees_leadership/t04_view_order.sql; the position added to
api/app/schemas/committees.py (Position), web/src/lib/live.ts (POSITION_ORDER)
and web/src/app/admin/committees/committees-form.tsx (POSITIONS).

Contract
- committee_members_position_valid adds digital_marketing
  (NOT VALID, then VALIDATED).
- dcab.committee_position_rank: 1..11 unchanged (founding_member 11),
  12 digital_marketing, then lifetime_general_member 13, convener 14,
  member 15.
- committee_public_v position_label: digital_marketing -> 'Digital Marketing';
  columns and other labels unchanged.

Tests: t04 (app) order and labels including the new position. Regression: all
folders.
