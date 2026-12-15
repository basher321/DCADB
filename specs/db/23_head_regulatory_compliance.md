# DB-23 Committee position: Head of Regulatory and Compliance

Why: the owner asked (2026-12-15) for a "Head of Regulatory and Compliance"
position on the Leadership page, below Director and above the Advisory Panel.
Applied migrations are never edited, so one migration adds it. Nothing else
changes.

Scope: db/migrations/0032_head_regulatory_compliance.sql; updated expectation in
db/tests/04_committees_leadership/t04_view_order.sql; the position added to
api/app/schemas/committees.py (Position), web/src/lib/live.ts (POSITION_ORDER)
and web/src/app/admin/committees/committees-form.tsx (POSITIONS).

Contract
- committee_members_position_valid adds head_regulatory_compliance
  (NOT VALID, then VALIDATED).
- dcab.committee_position_rank: 1..5 unchanged (director 5),
  6 head_regulatory_compliance, then adviser 7 ... member 16 (each old rank
  from 6 up moves down one; relative order unchanged).
- committee_public_v position_label: head_regulatory_compliance ->
  'Head of Regulatory and Compliance'; columns and other labels unchanged.

Tests: t04 (app) order and labels including the new position. Regression: all
folders.
