# DB-16 Committee position: Vice President & General Secretary

Why: the owner asked (2026-11-28) for "Vice President & General Secretary" in
the admin committees position list. Applied migrations are never edited, so
one migration adds it.

Scope: db/migrations/0020_vp_general_secretary.sql; updated expectation in
db/tests/04_committees_leadership/t04_view_order.sql.

Contract
- committee_members_position_valid adds vice_president_general_secretary
  (NOT VALID, then VALIDATED).
- dcab.committee_position_rank: 1 founder_president, 2 sr_vice_president,
  3 vice_president, 4 vice_president_general_secretary, then the earlier
  ranks 4..13 each move down by one (director 5 ... member 14).
- committee_public_v position_label: vice_president_general_secretary ->
  'Vice President & General Secretary'; columns and other labels unchanged.

Tests: t04 (app) order and labels including the new position. Regression: all
folders.
