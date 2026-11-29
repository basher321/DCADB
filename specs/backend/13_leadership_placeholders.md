# BE-13 Leadership: empty position cards

Why: the owner asked (2026-11-28) that the Leadership page show a card with a
placeholder image for positions nobody holds, only for the positions an admin
selects on the admin Committees page.

Scope: api/app/services/settings_service.py, api/app/api/admin_committees.py,
api/app/schemas/committees.py,
api/tests/test_committees.py, web/src/app/admin/committees/committees-form.tsx,
web/src/app/leadership/page.tsx, web/src/components/leadership.tsx,
web/src/lib/data.ts, web/src/lib/live.ts, web/public/leader-placeholder.svg.
site_settings already stores any known key (BE-09 contract 6), but its guard
site_settings_no_secret (0016) refused the codes general_secretary and
vice_president_general_secretary because they contain "secret". Migration
0024_settings_secretary.sql narrows the guard to secret(?!ar): secretary is
allowed; secret, secrets, client_secret, password, api keys stay refused.
SQL test db/tests/15_settings_secretary/t01.

Contract
- Site setting leadership.placeholder_positions (public): a JSON list of
  position codes (the committee Position values), no repeats, at most 14.
  Missing setting = empty list.
- GET /v1/admin/leadership/placeholder-positions (content staff: admin,
  super_admin, content_editor) -> {"positions": [...]}.
- PUT same path, body {"positions": [...]} (extra fields forbidden, codes
  validated as Position) -> {"positions": [...]}; saved through
  settings_service.put, so it writes the settings.changed audit row and a
  revision in the same transaction. A repeated code -> 422 validation_error.
- Leadership page: positions are shown in rank order; for each selected
  position with no current person in the central committee, one card with
  the placeholder image and the position name, no name, no View Profile
  button. Positions that have people are unchanged. The home page section is
  unchanged.

Tests: test_committees.py - content_editor saves and reads the list, the
public settings show it, a repeat is 422, a member cannot save it.
