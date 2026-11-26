# Plan: BE-07 Events, training and certificates (specs/backend/07_events_training.md)

Written 2026-11-26 from CLAUDE.md, specs/db/06_events_training.md (and
db/migrations/0011_events_training.sql: trigger messages, views),
specs/backend/05 and 06 and the BE-07 spec. Host mapping as before:
backend/ -> api/, /api/v1 -> /v1, tests via python tools/test_api.py on
dcenter_staging, Session + text() with :name.

## 0. Spec vs schema (no database change)
- Codes match DB-06: ticket_code ^[A-Z2-7]{10}$, certificate verify_code
  ^[A-Z2-7]{16}$ (random_code), certificate_no from the column DEFAULT
  next_doc_no('CERT','certificate',5) = next_number('certificate:YYYY').
- Trigger errors (restrict_violation): 'registration is closed', 'members
  only event', 'event is full', 'members only course', 'course is full';
  duplicates are unique_violation on the partial unique indexes. Every
  INSERT/UPDATE that can raise them runs in a SAVEPOINT (db.begin_nested())
  and the message is mapped to the answer; seats are never counted in
  Python.
- Courses have no registration-window trigger: enrolment needs status
  published and (starts_on NULL or starts_on >= Dhaka today) - a state
  check, not a seat check.
- Fulfilment purposes event_fee / training_fee use invoices.
  event_registration_id / training_enrolment_id (DB-06 additions).
- Online-event confirmation emails say the link is in the portal; the link
  is never put in an email or a public answer.
- Dev-server checks (guide step 6): tests/smoke_staging.py gets the three
  BE-07 requests (read-only, staging) - no dev server or port on this host.
- Job: cli cancel-unpaid-registrations, run through jobs/membership_job.py
  (renamed purpose: any cli job) with --staging for staging.

## 1. Files
1. api/app/services/event_service.py: public lists/detail (event_public_v),
   admin create/update/publish/complete/cancel/list, cover, slug maker,
   registrations list and CSV, update notifications.
2. registration_service.py: register (member/guest/waitlist), cancel,
   promote, fulfilment handler event_fee, unpaid-job part.
3. checkin_service.py: check_in.
4. training_service.py: public lists (course_public_v), enrol, withdraw,
   admin CRUD, complete/fail (+ certificate in the same transaction),
   fulfilment training_fee, cpd.
5. certificate_service.py: issue (one per source, savepoint +
   unique index), bulk issue for an event, membership certificate, list,
   revoke, PDF on first request (stored once).
6. certificate_pdf.py: reportlab landscape A4, segno QR as PNG image,
   REVOKED watermark.
7. fulfilment.py: register("event_fee"), register("training_fee").
8. api/: public_events.py, member_events.py, admin_events.py,
   admin_training.py, certificates.py; schemas/: events.py, training.py,
   certificates.py.
9. member_service.py: overview gets next_event (only this change);
   schemas/members.py Overview gains next_event (needed for the response
   model; flagged).
10. cli.py: cancel-unpaid-registrations; jobs/membership_job.py accepts it.
11. main.py wiring.
12. Tests: test_events_public, test_registrations, test_checkin,
    test_training, test_certificates, test_admin_events; conftest fixtures
    make_event / make_course (SQL, inside the test transaction).
13. tests/smoke_staging.py: three BE-07 GETs (flagged, acceptance only).

## 2. Routes (SQL order, locks, errors, notifications, audit)
Public (60/min/IP): event_public_v / course_public_v only; never
online_url; cover files only when the event/course is published or
completed (view lookup). Certificate verify: regex first (no query), then
certificate_verification_v.
register: SELECT event (published) FOR SHARE; price (active member ->
fee_member else fee_public; members_only + not member -> 403);
guest: public and fee_public = 0 else 401 sign_in_required;
SAVEPOINT INSERT registration (confirmed or pending_payment); on 'event is
full' and join_waitlist -> SAVEPOINT INSERT waitlisted; other trigger
messages -> 409/403; unique_violation -> 409 already_registered; paid ->
INSERT invoice event_fee due in 24 h; notify (free: confirmed with ticket);
audit event.registered; commit; 201.
cancel (member): FOR UPDATE registration (own); rules (before start; paid
confirmed only until 48 h before -> too_late_to_cancel); UPDATE cancelled;
cancel open invoice; paid confirmed -> notify finance "Refund requested";
audit; commit.
check-in: parse code (strip DCAB-TICKET:); FOR UPDATE registration;
results not_found / wrong_event / not_confirmed / already_checked_in (from
event_attendance) / checked_in (INSERT attendance, audit). 200 always.
promote: FOR UPDATE; waitlisted only; SAVEPOINT UPDATE to confirmed or
pending_payment (capacity trigger) -> event_full; invoice if paid; notify;
audit.
cancel event: FOR UPDATE event; status cancelled; cancel open invoices of
its registrations; notify each non-cancelled user (guests: email only);
one finance notification listing paid registrations; audit.
issue certificates: one INSERT ... SELECT for all checked-in registrations
with user_id and no valid certificate (NOT EXISTS + partial unique index)
RETURNING; then one notification each; audit with counts.
training complete: FOR UPDATE enrolment; status enrolled only (else 409
invalid_status); UPDATE completed + points; INSERT certificate (training);
notify; audit; one commit.

## 3. Status changes
| From | Action | To | Who |
|---|---|---|---|
| (new) | register free | confirmed | member/guest |
| (new) | register paid | pending_payment (+ invoice) | member |
| (new) | full + join_waitlist | waitlisted | member/guest |
| pending_payment | invoice paid (fulfilment) | confirmed | BE-06 |
| pending_payment | 24 h, invoice open | cancelled (+ invoice cancelled) | job |
| waitlisted | promote | confirmed / pending_payment | event staff |
| waitlisted, pending_payment, confirmed (free) | cancel before start | cancelled | member |
| confirmed (paid) | cancel >= 48 h before start | cancelled + finance notified | member |
| enrolment (new) | enrol free / paid | enrolled / pending_payment | member |
| pending_payment | paid | enrolled | BE-06 |
| pending_payment, enrolled | withdraw before start | withdrawn | member |
| enrolled | complete / fail | completed (+ cert, points) / failed | event staff |
Fulfilment raises FulfilmentError when the registration/enrolment is no
longer pending_payment-or-done (cancelled/withdrawn), so BE-06 does not
post and alerts finance.

## 4. Certificates: idempotent and fast
Bulk issue is a single INSERT ... SELECT ... WHERE NOT EXISTS (valid
certificate for the registration) ... ON CONFLICT DO NOTHING RETURNING id,
user_id, title; verify codes are generated in SQL-safe form by passing a
list of random_code(16) values joined by row number (one Python list, one
statement). The partial unique index (registration_id WHERE status =
'valid') is the final guard. 500 attendees = one INSERT plus 500 small
notification inserts; well under 30 s.

## 5. Commands later
1. python tools/deploy_api.py (no new package, no env change).
2. python tools/test_api.py on staging; counts before/after; staging files
   folder listing.
3. tests/smoke_staging.py (staging, read only).
4. git commit.

## 6. Coverage
Functional rules: triggers decide seats/windows/members-only (section 0);
24 h job; online_url only in /me/events for confirmed and not ended;
guests: free public only, no invoices, no certificates (user_id needed);
certificates once per source (unique index + NOT EXISTS), never deleted,
public check only via the view; audit + notifications everywhere.
Edge cases: last seat (trigger lock), late payment (fulfilment raises),
double scan, wrong event, cancelled event list to finance, expired member
keeps registration (no re-check), course completed twice (409), membership
certificate twice (same returned).
Tests: one file per spec group (section 1.12). Acceptance: commands 2-3.

## 7. Review (2026-11-26)
Checked: no Python seat counting; online_url never in public views or
emails; guests cannot reach invoices (paid -> 401) or certificates
(user_id required); certificates idempotent; public routes read views
only (cover lookups use event_public_v/course_public_v); every change
audited; no new package; outside-Scope items 9 (schemas/members.py) and 13
(smoke script) flagged; tests use tmp_path, the gateway guard and
rolled-back transactions.
Gap fixed: training enrolment window has no trigger, so the plan states the
published/not-started check explicitly (state, not seats).
