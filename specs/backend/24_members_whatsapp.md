# BE-24 Admin: WhatsApp each member, and the members' WhatsApp group

Why: the owner asked (2026-12-15) to reach all members on WhatsApp with the
mobile numbers in the database (69 of 73 active members have one), and chose
(2026-12-15): 1. a WhatsApp button per member in the admin portal; 2. a
WhatsApp group the members join from an invite link sent with the existing
bulk email. No automatic WhatsApp sending (no WhatsApp Business API).
Nothing else in the software is added or removed.

Scope: api/app/services/member_service.py (admin_list selects u.phone),
api/app/schemas/members.py (AdminMemberRow.phone), a test in
api/tests/test_chat_whatsapp_ai.py; web/src/app/admin/members/ (new page),
web/src/app/admin/dashboard.tsx (the "Member database" chip links to it),
web/src/app/globals.css (one style). No migration, no new package.

Contract
- GET /v1/admin/members (members_view, unchanged) items also carry phone
  (+8801XXXXXXXXX or null). The same staff already see it on the detail.
- /admin/members (staff with members_view; others see a no-access note):
  every member of the chosen status (default active; all pages of 100),
  search by name, member no., number or type; a ready message with {name};
  per member a WhatsApp link (computer: web.whatsapp.com/send, phone: wa.me)
  that opens the chat with the message filled in; the website never sends.
  "Copy all numbers" copies the shown numbers, one per line. Links already
  opened are marked on the page (not stored).
- Part 2 needs no code: the owner creates the group and gives its invite
  link; it is sent to active members with the existing Bulk email page.

Tests: the list returns phone to staff with members_view; members and
signed-out callers are refused (403/401). Regression: all folders.
