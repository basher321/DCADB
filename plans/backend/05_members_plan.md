# Plan: BE-05 Members, directory, QR check, digital ID, renewals, upgrades
(specs/backend/05_members.md)

Written 2026-11-26 from CLAUDE.md, specs/db/03_membership.md, 03b, 05,
specs/backend/04_applications.md and the BE-05 spec, checked against the
staging schema and sample data. Host mapping as before: backend/ -> api/,
/api/v1 -> /v1, tests via python tools/test_api.py on dcenter_staging.

## 0. Where the spec meets the real schema (adaptations)

| Spec | Database / here | Why |
|---|---|---|
| verify code ^[A-Z2-7]{16}$ | ^[A-Z0-9]{22,64}$ | BE-04 cards are 22 chars (DB CHECK 22..64); staging sample codes are like SAMPLE0000000000000001. Lower-case or wrong length still 404 with no query. |
| upgrade "higher display_order" | higher fee_poisha (then sort_order) | staging sort_order is student 1, professional 2, life 3, general 4: by sort_order general would rank above life and general -> professional would be refused, which contradicts the spec's tests and "life is the highest". By fee: student 500 < general 1,000 < professional 2,000 < life 25,000 tk. |
| member status archived, archived_at | terminated, terminated_at | members CHECK list is active, expired, suspended, terminated |
| show_in_directory, full_name, organization | directory_visible, display_name, organization_name | DB-03 names |
| outbound dedupe_key | payload {"dedupe_key": ...} | no such column and no database change allowed; lookup by template + user_id + payload->>'dedupe_key' |
| invoice purpose renewal / upgrade | renewal_fee (membership_period_id), upgrade_fee (change_request_id) | DB-05 purposes and CHECKs |
| dev server checks (step 7) | api/tests/smoke_staging.py run on the server against dcenter_staging through the cPanel runner (TestClient, GET only) | no dev server or port on this host |
| python -m app.cli ... on staging | api/jobs/membership_job.py <command> [--date] [--staging] via the cPanel runner | no terminal; --staging uses ~/.dcab_db.json staging credentials, else the live env |

## 1. Files

1. api/requirements.txt: segno==1.6.6.
2. api/app/services/validity.py (new): period_end_for, next_renewal_period.
   approval_service.valid_until_for becomes a thin wrapper
   (one_time -> None, else period_end_for(day)); same results, BE-04 tests
   unchanged.
3. api/app/services/member_service.py (new): own member lookup
   (not_a_member), overview, profile update, photo change, digital id,
   admin list/detail/update/status; photo_url builder.
4. api/app/services/renewal_service.py (new): renewal_state, start_renewal,
   mark_renewal_paid.
5. api/app/services/upgrade_service.py (new): options, request, cancel,
   admin list/approve/reject, mark_upgrade_paid.
6. api/app/services/membership_jobs.py (new): expire_members,
   queue_renewal_reminders.
7. api/app/api/public_members.py, member_portal.py, admin_members.py (new).
8. api/app/schemas/members.py (new).
9. api/app/cli.py: expire-members and queue-renewal-reminders commands
   (--date, default Dhaka today; check current_database() equals
   DCAB_EXPECTED_DB; print counts).
10. Tests: test_validity (inside test_renewals), test_public_members,
    test_member_portal, test_renewals, test_upgrades, test_admin_members,
    test_membership_jobs.
11. api/app/main.py: include the three routers.

Outside the Scope list, needed here (flagged):
12. api/app/core/storage.py: save_upload(..., images_only=False) so the
    photo route refuses PDF with 415 (BE-04 behaviour unchanged).
13. api/tests/conftest.py: autouse reset of the stats cache; fixture
    make_member(db, ...) inserting user + member + card + period by SQL.
14. api/jobs/membership_job.py and api/tests/smoke_staging.py (section 0).

## 2. Package
segno==1.6.6: pure-Python QR codes, writes SVG and PNG without other
packages; SVG output has no script and no links.

## 3. Routes

Public (rate limits: 60/min/IP; verify 30/min/IP)
- GET /v1/membership/stats: cached 5 min per process; SELECT category
  code, name, count FROM members m JOIN membership_categories c WHERE
  m.status = 'active' GROUP BY; percent = round(count*100/total, 1). Reads
  members (counts only) because neither view has the category code and the
  directory view hides members who chose not to be listed; no personal
  column is read. 200.
- GET /v1/directory: SELECT ... FROM member_directory_v WHERE optional
  division, category_name (by code -> name subquery), q ILIKE escaped on
  full_name, profession, organization, city; ORDER BY full_name, id;
  LIMIT/OFFSET; count. q > 60 -> 422; limit 1..50. photo_url =
  https://<api host>/v1/files/member-photos/<id>?v=<first 12 hex of
  sha256(storage key)> or null.
- GET /v1/files/member-photos/{member_id}: SELECT photo_storage_key FROM
  member_directory_v WHERE id; none or no photo -> 404; If-None-Match equal
  -> 304; FileResponse inline with Cache-Control public, max-age=86400,
  ETag, nosniff.
- GET /v1/verify/{code}: regex first (no query on failure) -> 404
  not_found "This ID could not be verified."; SELECT FROM
  member_verification_v WHERE verify_code; checked_at = now (UTC ISO).

Member portal (require_user; SELECT member WHERE user_id = me, else 404
not_a_member; every query uses that member id)
- GET /v1/me/member: member + category name; days_left = (valid_until -
  Dhaka today) days, 0 if negative, null for lifetime; unread
  notifications count; open invoices count.
- PATCH /v1/me/member: allowed fields only (extra -> 422); FOR UPDATE;
  UPDATE changed columns; audit member.profile_updated {changed: {field:
  [old, new]}}; commit.
- POST /v1/me/member/photo: storage.save_upload(images_only, max 2 MB,
  folder public/member-photos/<member id>) -> 413/415; UPDATE
  photo_storage_key; audit member.photo_changed; commit.
- GET /v1/me/membership: periods newest first; renewal_state; upgrade
  options and open request.
- POST /v1/me/membership/renew: SELECT member FOR UPDATE (serialises double
  clicks); category one_time -> 409 not_renewable; existing
  pending_payment renewal period -> 200 with it and its live invoice;
  window checks (too_early / must_reapply); next_renewal_period; INSERT
  membership_periods (renewal, pending_payment, fee from the member's
  current category); INSERT invoice renewal_fee; audit
  membership.renewal_started; commit; 201.
- POST /v1/me/membership/upgrade: FOR UPDATE member; target active,
  different, higher fee -> else 422 invalid_upgrade; open request
  (requested, or approved with no paid upgrade) -> 409 request_exists;
  INSERT change request; audit membership.upgrade_requested; commit; 201.
- POST /v1/me/membership/upgrade/cancel: FOR UPDATE the open request (none
  -> 404 not_found); cancel its open invoice; status cancelled; audit
  membership.upgrade_cancelled; commit; 200.
- GET /v1/me/digital-id: active card code; verify_url =
  PUBLIC_BASE_URL/verify/<code>; segno SVG (xmldecl off, no svgns links).
- GET /v1/me/digital-id/qr.png: segno PNG scale 10; no-store.

Admin (GET: admin, finance; writes: admin)
- GET /v1/admin/members: filters + q (member_no, display_name, users.email,
  escaped) + expiring_within_days (valid_until between Dhaka today and
  today + n); ORDER BY member_no; count.
- GET /v1/admin/members/{id}: member, email, phone, periods, invoice
  summaries (member_id or period/change request of this member), change
  requests, last 20 audit rows (entity member).
- PATCH /v1/admin/members/{id}: FOR UPDATE; changed fields; audit
  member.updated {changed}; commit.
- POST suspend|restore|archive: FOR UPDATE; transitions in section 4 else
  409 invalid_status {status}; status_note = reason; audit
  member.suspended|restored|archived {reason, from_status}; commit.
- GET /v1/admin/change-requests?status=: list with member_no, names,
  categories, fee.
- POST /v1/admin/change-requests/{id}/approve: FOR UPDATE; requested only
  (409 invalid_status); UPDATE approved, decided_by/at; INSERT invoice
  upgrade_fee total = target fee; notify membership.upgrade_approved;
  audit membership.upgrade_approved; commit.
- POST /v1/admin/change-requests/{id}/reject {note}: requested only;
  rejected, decided_by/at, note; notify membership.upgrade_rejected; audit;
  commit.

Hand-offs (no commit; the caller's transaction)
- mark_renewal_paid(db, period_id): FOR UPDATE period and member; already
  active -> False; invoice for the period must be paid -> else False;
  period active; members.valid_until = period_end; status expired ->
  active; active card valid_until too; notify membership.renewed; audit
  membership.renewed. True.
- mark_upgrade_paid(db, request_id): FOR UPDATE request and member;
  upgrade invoice must be paid; member already in the target category ->
  False; request approved if requested (decided_at); category; INSERT
  period (upgrade, active, today, end per validity or NULL); valid_until
  and card valid_until; notify membership.upgraded; audit
  membership.upgraded. True.

Jobs
- expire_members(db, today): UPDATE members SET status 'expired' WHERE
  status 'active' AND valid_until < today RETURNING id; one audit row
  member.expired_batch {count, date}.
- queue_renewal_reminders(db, today): for d in (30, 7): active members,
  category annual, valid_until = today + d; skip when an outbound message
  with template membership.renewal_reminder, same user and the dedupe key
  exists; notify (payload dedupe_key). One audit row
  member.renewal_reminders_batch {count, date}.

## 4. Status changes and flows

| From | Action | To | Who |
|---|---|---|---|
| active | valid_until passed | expired | job |
| active, expired | suspend | suspended | admin |
| suspended | restore | active (valid_until NULL or >= today) / expired | admin |
| any but terminated | archive | terminated | admin |
| expired | renewal paid | active | BE-06 via mark_renewal_paid |

Renewal: renew -> period pending_payment + open renewal_fee invoice ->
(paid) mark_renewal_paid -> period active, valid_until = period_end.
Upgrade: request (requested) -> admin approve (approved + open upgrade_fee
invoice) -> (paid) mark_upgrade_paid -> category changed, upgrade period;
or admin reject (rejected); or member cancel (cancelled, invoice
cancelled).

## 5. Commands run later
1. python tools/deploy_api.py --pip: code + segno into the app's own
   virtualenv; restarts the live API (owner's yes, guide step 5).
2. python tools/test_api.py: staging only, rolled back, files in tmp_path;
   counts before/after via tools/remote_db.py sql staging; listing of
   ~/dcab_files/staging before/after.
3. Smoke check (guide step 7): run tests/smoke_staging.py on the server
   (GET stats, directory?q=rahman, verify/<sample code>) - staging, read
   only.
4. Owner's yes, then: jobs/membership_job.py queue-renewal-reminders
   --date <date> --staging. This writes reminder notifications/emails to
   staging (sample data only; the outbox is never sent from staging).
5. git commit.

## 6. Coverage
Functional rules: public routes read the two views (stats reads counts
only, see section 3); member routes look up by user_id; prices only from
membership_categories; one pending renewal (FOR UPDATE + reuse) and DB
partial unique invoice per period; Dhaka dates from core.numbers.
dhaka_today; new photo key -> new ETag/photo_url; audit everywhere, one
summary row per job run.
Edge cases: covered in sections 0 and 3 (QR regex, suspended, hidden photo,
double renew, 400 days, life upgrade, unpaid upgrade cancel, jobs twice,
q 61).
Tests: each spec test group -> the seven files in section 1.
Acceptance: commands 2-4.

## 7. Open questions
None blocking; the adaptations in section 0 are reported to the owner.

## 8. Review (2026-11-26)
Checked: no public route returns email, phone, user id or another
member's code; member routes only use the caller's member id; no fee in
code; dates via Dhaka today; every change audited; nothing deleted
(old photos stay); only segno added; outside-Scope items 12-14 flagged;
tests use tmp_path and rolled-back transactions.
Gap fixed: stats reads members for counts only (the views cannot give the
by-category totals of all active members); documented instead of reading
the directory view, which would undercount hidden members.
