# BE-05 Members, directory, QR check, digital ID, renewals and upgrades

Purpose
Give approved members their portal (overview, profile, membership, digital
ID), give the public the statistics bar, the member directory and QR
verification, give admins the member database and upgrade decisions, and
create renewal and upgrade invoices, using the DB-03, DB-05 and DB-08 tables
and the BE-04 storage and numbering code.

Scope
Exactly these files and changes, nothing else:
- backend/requirements.txt: add segno (QR codes), pinned with ==.
- backend/app/services/member_service.py, renewal_service.py,
  upgrade_service.py, membership_jobs.py, validity.py (the 31 December rule
  moved here from approval_service and reused by both; approval_service
  imports it)
- backend/app/api/public_members.py, member_portal.py, admin_members.py
- backend/app/schemas/members.py
- backend/app/cli.py: add expire-members and queue-renewal-reminders
  commands.
- backend/tests/test_public_members.py, test_member_portal.py,
  test_renewals.py, test_upgrades.py, test_admin_members.py,
  test_membership_jobs.py
- main.py wiring only.
No payment collection (BE-06 calls the hand-off functions below), no events
or certificates, no frontend, no database change.

Contract
1. Validity (app/services/validity.py, pure functions, Dhaka dates)
   - period_end_for(start_date): 31 December of start_date's year, or of the
     next year when start_date is on or after 1 October.
   - next_renewal_period(valid_until, today): if valid_until >= today, start
     = valid_until + 1 day (normally 1 January) and end = 31 December of
     that year; if valid_until < today, start = today and end =
     period_end_for(today).
2. Public routes (no login; rate limited per IP: 60 per minute)
   GET /api/v1/membership/stats - {total, by_category: [{code, name,
     count, percent}]} for active members; cached in memory for 5 minutes.
   GET /api/v1/directory?q=&division=&category=&page=&limit= - from
     member_directory_v only; q at most 60 characters matches name,
     profession, organization or city (contains, case-insensitive, % and _
     treated as text); limit 1..50 (default 20). Each item: id, full_name,
     profession, organization, designation, city, division, category_name,
     photo_url (or null).
   GET /api/v1/files/member-photos/{member_id} - only when that member is in
     member_directory_v and has a photo; otherwise 404. Cache-Control public,
     max-age 86400, ETag from the photo's sha256 or storage key.
   GET /api/v1/verify/{verify_code} - code must match ^[A-Z2-7]{16}$ (else
     404); from member_verification_v only: {member_no, full_name,
     category_name, status, valid_until, is_valid, checked_at}. Unknown
     code: 404 code not_found with the message "This ID could not be
     verified." Rate limited 30 per minute per IP.
3. Member portal (require_user and the user has a members row; otherwise
   404 code not_a_member)
   GET  /api/v1/me/member - overview: member_no, full_name, category,
     status, joined_on, valid_until, days_left (null for lifetime; 0 when
     expired), unread_notifications, open_invoices count.
   PATCH /api/v1/me/member - profession, organization, designation, city,
     division, bio, show_in_directory. full_name is not editable here (an
     admin changes it). Audit member.profile_updated.
   POST /api/v1/me/member/photo (multipart file) - JPEG or PNG, at most 2 MB,
     checked and re-saved by storage (BE-04 rules), saved under
     public/member-photos/<member_id>/<uuid>.jpg|png; replaces
     photo_storage_key (the old file stays on disk). Audit
     member.photo_changed.
   GET  /api/v1/me/membership - category, status, valid_until, periods
     (newest first), renewal: {allowed, reason, next_period_start,
     next_period_end, fee_poisha, open_invoice}, upgrade: {open_request,
     options: higher active categories with fees}.
   POST /api/v1/me/membership/renew
     - Only yearly categories (life: 409 code not_renewable).
     - Allowed when valid_until is within 90 days from today, or already
       passed by at most 365 days; passed by more: 409 code must_reapply;
       more than 90 days left: 409 code too_early.
     - Only one pending renewal: an existing pending_payment renewal period
       is returned again (200) instead of a new one.
     - Creates membership_periods (source renewal, pending_payment, dates
       from next_renewal_period, fee from the member's current category)
       and an open invoice (purpose renewal, INV- number). Audit
       membership.renewal_started. 201 {period, invoice}.
   POST /api/v1/me/membership/upgrade {to_category_code, note?}
     - Target must be active, different, and have a higher display_order;
       otherwise 422 code invalid_upgrade. One open request (409
       request_exists). Creates membership_change_requests (requested).
       Audit membership.upgrade_requested. No admin notification; it
       appears in the admin change-requests list.
   POST /api/v1/me/membership/upgrade/cancel - the open request becomes
     cancelled; its open invoice, if any, is cancelled. Audit.
   GET  /api/v1/me/digital-id - {member_no, full_name, category_name,
     status, valid_until, verify_url (PUBLIC_BASE_URL/verify/<code>),
     qr_svg (segno SVG of verify_url, no external references)}.
   GET  /api/v1/me/digital-id/qr.png - PNG of the same QR, scale 10,
     Cache-Control no-store.
4. Admin (require_roles("admin"); GET routes also allow "finance")
   GET  /api/v1/admin/members?q=&status=&category=&division=
     &expiring_within_days=&page=&limit= - q matches member_no, name or
     email; ordered by member_no.
   GET  /api/v1/admin/members/{id} - member, user email and phone, periods,
     invoices (summary), change requests, last 20 audit rows.
   PATCH /api/v1/admin/members/{id} - full_name, profession, organization,
     designation, city, division, bio, show_in_directory. Audit
     member.updated with changed fields (old and new).
   POST /api/v1/admin/members/{id}/suspend|restore|archive {reason 5..300}
     - suspend: active or expired -> suspended; restore: suspended ->
       active if valid_until is NULL or today or later, else expired;
       archive: any -> archived with archived_at. Wrong status: 409
       invalid_status. The member's login account is not changed (BE-03
       handles accounts). Audit member.suspended / restored / archived.
   GET  /api/v1/admin/change-requests?status=requested
   POST /api/v1/admin/change-requests/{id}/approve - requested only; creates
     an open invoice (purpose upgrade, total = the target category's fee;
     no credit for the current period in this version) and notifies the
     member with a queued email membership.upgrade_approved. The category
     changes only when that invoice is paid (hand-off below). Audit.
   POST /api/v1/admin/change-requests/{id}/reject {note} - status rejected,
     decided_by/at, member notified. Audit.
5. Payment hand-offs (called by BE-06 inside its own transaction)
   - mark_renewal_paid(conn, period_id): period active; members.valid_until
     = period_end; status expired -> active. Audit membership.renewed.
     Notification + email membership.renewed.
   - mark_upgrade_paid(conn, change_request_id): request approved (if not
     already) with decided_at; members.category_id = target; a new period
     (source upgrade, active, from today; end per validity for yearly,
     NULL for one_time; valid_until set the same way); notification + email
     membership.upgraded. Audit membership.upgraded.
   Each is idempotent: calling it twice changes nothing the second time.
6. Daily jobs (app/services/membership_jobs.py and cli.py)
   - expire_members(conn, today): active members with valid_until < today
     -> expired. Returns the count. Audit one row member.expired_batch with
     the count and date (not one row per member).
   - queue_renewal_reminders(conn, today): for active yearly members whose
     valid_until is exactly today + 30 or today + 7: one notification and
     one queued email membership.renewal_reminder with dedupe_key
     renewal_reminder:<member_id>:<valid_until>:<30|7>; an existing
     dedupe_key is skipped. Returns the count.
   - CLI: python -m app.cli expire-members [--date YYYY-MM-DD] and
     queue-renewal-reminders [--date YYYY-MM-DD]; both default to today in
     Dhaka, print counts, and refuse unless the connected database is
     DCAB_EXPECTED_DB.

Functional rules
- Public routes read only member_directory_v and member_verification_v and
  never return email, phone, user id or verify code (except a member's own
  code in their digital ID).
- A member sees and changes only their own record.
- Renewal and upgrade prices always come from membership_categories; a
  member never pays twice for the same period (one pending renewal, one
  open invoice per period).
- Dates and validity always follow the 31 December rule in Asia/Dhaka.
- A changed photo shows at once on the directory and leadership (new key,
  new ETag).
- Every change writes an audit row; jobs write one summary row per run.

Edge cases
- QR code with lower-case letters or wrong length: 404 without a database
  query.
- Member suspended: QR check says is_valid false; directory hides them;
  portal still opens.
- Member hidden from the directory: their photo URL returns 404 to the
  public.
- Renewal clicked twice: the same pending period and invoice are returned.
- Renewal after expiry by 400 days: must_reapply.
- Upgrade from life to anything: invalid_upgrade (life is the highest).
- Upgrade approved but never paid: the member stays in their old category;
  cancelling the request cancels the invoice.
- Jobs run twice on the same day: the second run expires nobody new and
  queues no duplicate reminders.
- Directory q of 61 characters: 422.

Non-functional rules
- Stats answer in under 50 ms (cached); directory search and QR check in
  under 100 ms with the sample data; the admin member list in under 200 ms.
- The QR SVG contains no script and no external link.
- Plain UTF-8, LF line endings, no byte-order mark.

Tests (each inside a rolled-back transaction; temporary STORAGE_ROOT from
tmp_path; members created by the test through SQL or the BE-04 approval
path)
- validity: start 2026-03-10 -> 2026-12-31; 2026-10-01 -> 2027-12-31;
  next_renewal_period before and after expiry.
- public: stats counts and percentages for test members; directory finds by
  part of a profession, hides suspended and hidden members, never returns
  email or verify_code; photo 404 for hidden member; verify returns
  is_valid true, false for expired and suspended, 404 for 'abc' and for an
  unknown code.
- portal: non-member gets not_a_member; overview days_left correct; profile
  edit ignores full_name (422 because extra fields are forbidden) and writes
  audit; photo upload of a 3 MB image 413, of a PDF 415, of a JPEG ok and
  the directory photo_url changes.
- renewals: life 409 not_renewable; 120 days left 409 too_early; 30 days
  left creates period (next calendar year) and invoice; second call
  returns the same; expired 10 days creates period from today;
  mark_renewal_paid extends valid_until and reactivates; calling it again
  changes nothing.
- upgrades: general -> professional request; second request 409; life ->
  anything 422; admin approve creates invoice; mark_upgrade_paid changes
  category and creates period; to life gives valid_until NULL; cancel
  cancels the open invoice; reject notifies the member.
- admin: member and content_editor 403; finance can GET but not PATCH;
  expiring_within_days filter; suspend/restore with reasons; restore of a
  member past valid_until gives expired.
- digital id: verify_url uses PUBLIC_BASE_URL and the member's code;
  qr_svg contains no "<script", no href and no external link; qr.png is a
  PNG.
- jobs: expire_members expires only past members and writes one audit row;
  reminders queued for +30 and +7 only, second run queues none.
All earlier backend tests must still pass.

Acceptance criteria
- pytest passes everything; counts of members, membership_periods,
  membership_change_requests, invoices, notifications, outbound_messages
  and audit_logs are unchanged after the run; nothing new in the real
  STORAGE_ROOT.
- On the dev server with the staging sample data: /api/v1/membership/stats
  shows about 10,000 members; /api/v1/directory?q=rahman returns results;
  /api/v1/verify/<a sample verify_code> returns is_valid.
- python -m app.cli queue-renewal-reminders --date <a date> run by Claude
  Code only after my yes, on staging, prints a count.

Assumptions
- BE-04 is complete; STORAGE_ROOT is set.
- Upgrades cost the full fee of the new category (no credit for time left).
- Renewal opens 90 days before expiry and is allowed up to 365 days after;
  later than that, the person applies again.
- Jobs are run by hand until the deployment step adds a schedule.
