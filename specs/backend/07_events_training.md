# BE-07 Events, training and certificates

Purpose
Run the association's events and training end to end: public lists,
registration and enrolment (free, paid, guests, waitlist), payment hand-off,
QR check-in, completion and CPD points, and certificates with PDFs and public
checking, using the DB-06 tables and the BE-04 to BE-06 building blocks.

Scope
Exactly these files and changes, nothing else:
- backend/app/services/event_service.py, registration_service.py,
  checkin_service.py, training_service.py, certificate_service.py,
  certificate_pdf.py
- backend/app/services/fulfilment.py: register event_fee and training_fee.
- backend/app/api/public_events.py, member_events.py, admin_events.py,
  admin_training.py, certificates.py
- backend/app/schemas/events.py, training.py, certificates.py
- backend/app/services/member_service.py: add next_event to the GET
  /api/v1/me/member overview (only this change).
- backend/app/cli.py: add cancel-unpaid-registrations.
- backend/tests/test_events_public.py, test_registrations.py,
  test_checkin.py, test_training.py, test_certificates.py,
  test_admin_events.py
- main.py wiring only.
No new packages (segno, reportlab and pillow are already there). No database
change. No frontend.

Contract
Roles: "event staff" = require_roles("admin", "content_editor").
Codes: ticket_code = random_code(10); certificate verify_code =
random_code(16); certificate_no CERT-YYYY-NNNNN from
next_number('certificate:YYYY').

1. Public (no login; rate limited 60 per minute per IP)
   GET /api/v1/events?when=upcoming|past&kind=&page=&limit= - from
     event_public_v; upcoming = ends_at >= now ordered by starts_at; past
     ordered by starts_at DESC; limit 1..50. Each item: slug, title,
     summary, kind, audience, mode, city, starts_at, ends_at,
     fee_member_poisha, fee_public_poisha, fee_display, seats_left,
     cover_url, registration_open (true/false with reason).
   GET /api/v1/events/featured - up to 3 upcoming featured (then soonest).
   GET /api/v1/events/{slug} - one, with description; never online_url.
   GET /api/v1/training?when=&page=&limit= and /api/v1/training/{slug} -
     from course_public_v, same style, with cpd_points and duration_text.
   GET /api/v1/files/event-covers/{event_id} and course-covers/{course_id}
     - only for published or completed ones; public cache headers.
   GET /api/v1/certificates/verify/{verify_code} - from
     certificate_verification_v: certificate_no, kind, title,
     recipient_name, issued_on, status, is_valid; unknown or malformed:
     404 "This certificate could not be verified."
2. Event registration
   POST /api/v1/events/{slug}/register
   Signed in: body {join_waitlist?: bool}.
   - Price: fee_member_poisha when the user has an active member; otherwise
     fee_public_poisha, and for a members_only event 403 code members_only.
   - Free: status confirmed, confirmed_at; notification and queued email
     event.registration_confirmed (is_mandatory) with the ticket code and,
     for online events, a note that the link is in the portal.
   - Paid: status pending_payment; invoice (purpose event_fee,
     event_registration_id, total = price, due in 24 hours); 201 with
     invoice_id so the frontend can start payment.
   Not signed in (guest): body {guest_name, guest_email, guest_phone?,
     join_waitlist?}; only public events with fee_public_poisha = 0;
     otherwise 401 code sign_in_required. Confirmed at once; queued email to
     guest_email with the ticket code.
   - Full: when the database trigger says 'event is full': if join_waitlist
     is true, create the registration as waitlisted and answer 201 with
     status waitlisted; otherwise 409 code event_full.
   - Closed: trigger says 'registration is closed' -> 409
     registration_closed; 'members only event' -> 403 members_only;
     duplicate -> 409 already_registered.
   - Audit event.registered (actor = user or NULL for guests).
   Fulfilment event_fee: registration pending_payment -> confirmed with
     confirmed_at; notification + email event.registration_confirmed. If the
     registration was cancelled meanwhile, raise so BE-06 does not post the
     payment (finance alerted).
3. Member event routes (require_user)
   GET  /api/v1/me/events?when=upcoming|past - the user's registrations with
     event details, status, ticket_code, ticket_qr_svg (segno SVG of the
     text "DCAB-TICKET:<ticket_code>"), checked_in_at, online_url only when
     the registration is confirmed and the event has not ended, and the
     open invoice if pending_payment.
   POST /api/v1/me/events/registrations/{id}/cancel
     - waitlisted, pending_payment (open invoice cancelled) or a free
       confirmed one: cancelled at any time before the event starts.
     - paid and confirmed: allowed until 48 hours before starts_at, else 409
       code too_late_to_cancel; finance users are notified "Refund
       requested: <ticket_code>"; no refund is made here.
     - Audit event.registration_cancelled.
4. Training
   POST /api/v1/training/{slug}/enrol (require_user) - members-only when
     fee_public_poisha is NULL; same price, free/paid and full rules as
     events (no waitlist: 409 course_full); paid -> invoice purpose
     training_fee. Fulfilment training_fee: pending_payment -> enrolled with
     enrolled_at.
   GET  /api/v1/me/training - enrolments with course and status.
   POST /api/v1/me/training/enrolments/{id}/withdraw - pending_payment or
     enrolled before the course starts; open invoice cancelled; paid ones
     notify finance as for events. Audit.
   GET  /api/v1/me/cpd - rows of cpd_summary_v for the user, plus total.
5. Check-in (event staff)
   POST /api/v1/admin/events/{id}/check-in {ticket_code? | registration_id?,
     method: qr_scan|manual}
   - ticket_code may be given as "DCAB-TICKET:XXXXXXXXXX" or the bare code.
   - Answers (200 with a result field, so a scanner screen can show it):
     checked_in {name, ticket_code}; already_checked_in {at, by};
     not_confirmed {status}; wrong_event {event title}; not_found.
   - Writes event_attendance for checked_in only; audit
     event.checked_in.
6. Admin events and training (event staff)
   POST /api/v1/admin/events, PATCH /api/v1/admin/events/{id} - all event
     fields from DB-06 (slug from the title when not given, made unique);
     edits to a published event's starts_at, venue or online_url notify
     confirmed registrants (event.updated).
   POST /api/v1/admin/events/{id}/cover (image, 5 MB, storage rules from
     BE-04, saved under public/event-covers/).
   POST /api/v1/admin/events/{id}/publish | /complete
   POST /api/v1/admin/events/{id}/cancel {reason} - status cancelled; every
     non-cancelled registration is notified (email to guests); open
     invoices cancelled; paid registrations are listed to finance in one
     notification. Registrations stay as they are for the record.
   GET  /api/v1/admin/events?status=&when=&q=&page=
   GET  /api/v1/admin/events/{id}/registrations?status=&q=&page= and
     registrations.csv (name, email, phone, status, ticket_code,
     checked_in_at). Audit event.exported for the CSV.
   POST /api/v1/admin/registrations/{id}/promote - waitlisted -> confirmed
     (free) or pending_payment with invoice (paid); capacity rules apply
     (409 event_full if no seat). Notification + email.
   POST /api/v1/admin/events/{id}/certificates/issue - for every checked-in
     registration with a user_id and no valid certificate: certificate kind
     event_attendance, title "Certificate of attendance: <event title>",
     recipient_name from the member or user. Idempotent. Returns counts.
     Each user gets a notification certificate_issued.
   Training admin: POST/PATCH /api/v1/admin/training, cover, publish,
     complete, list; GET /api/v1/admin/training/{id}/enrolments;
     POST /api/v1/admin/enrolments/{id}/complete {cpd_points_awarded?}
     (default the course's cpd_points; status completed with completed_at;
     a training certificate is issued in the same transaction) and
     /fail {note}.
   Every admin change writes an audit row.
7. Certificates
   GET  /api/v1/me/certificates - the user's certificates, newest first,
     with verify_url (PUBLIC_BASE_URL/certificates/verify/<code>).
   POST /api/v1/me/certificates/membership - issues a membership
     certificate for the member's current active period if none is valid
     (title "Membership certificate <year>"); otherwise returns the existing
     one. 404 not_a_member for non-members.
   GET  /api/v1/me/certificates/{certificate_no}.pdf - owner or event staff;
     PDF made on first request with reportlab (landscape A4, association
     name, title, recipient name, issued date in Dhaka, certificate number,
     verify URL and a QR code image of it), stored under
     private/certificates/<year>/<certificate_no>.pdf with key and sha256
     saved once; later requests serve the stored file. Revoked certificates
     still download but carry the word REVOKED across the page.
   POST /api/v1/admin/certificates/{id}/revoke {reason 5..300} - admin only;
     audit certificate.revoked; owner notified.
8. Job: python -m app.cli cancel-unpaid-registrations - pending_payment
   registrations and enrolments older than 24 hours whose invoice is still
   open: cancel them and their invoice; notify the person. Prints counts.
   Refuses unless the database is DCAB_EXPECTED_DB.

Functional rules
- Capacity, registration windows and members-only rules are enforced by the
  database triggers; the backend turns their errors into clear answers and
  never checks seats in Python alone.
- Paid places are held for at most 24 hours; then the job releases them.
- The online meeting link is given only to confirmed registrants of an event
  that has not ended.
- Guests cannot pay and cannot get certificates; they can attend free public
  events.
- Certificates are issued once per source, never deleted, and checked
  publicly only through certificate_verification_v.
- Every change writes an audit row; every outcome the person must know about
  sends a notification (and a queued email).

Edge cases
- Two people take the last seat at once: one confirmed or pending, the other
  gets event_full (or waitlisted if asked).
- Payment arrives after the 24-hour job cancelled the registration: the
  event_fee fulfilment raises, BE-06 does not post the payment and alerts
  finance (who refund it).
- Ticket scanned twice: second answer already_checked_in with the first
  time.
- Ticket from another event scanned: wrong_event.
- Event cancelled after people paid: they are notified, finance gets the
  list; refunds use BE-06.
- Member becomes expired after registering for a members-only event: the
  registration stays valid.
- Course completed twice: the second is refused (status already completed),
  no second certificate.
- Membership certificate requested twice: the same certificate is returned.

Non-functional rules
- Event lists answer in under 150 ms and check-in in under 100 ms with the
  sample data; issuing certificates for 500 attendees finishes in under 30
  seconds.
- Plain UTF-8, LF line endings, no byte-order mark.

Tests (each inside a rolled-back transaction; temporary STORAGE_ROOT;
gateway never called; events and courses created by the test)
- public: upcoming and past lists and order; drafts hidden; no online_url
  anywhere; featured returns at most 3; seats_left correct; certificate
  verify valid, revoked and 404.
- registrations: member pays member price, non-member public price;
  members_only gives 403 to non-members; free confirmed with outbox row;
  paid creates invoice event_fee and pending_payment; posting that invoice
  through BE-06 post() confirms it; capacity 1 with two users gives
  event_full then waitlisted when asked; guest on free public event ok,
  guest on paid event 401 sign_in_required; duplicate 409; cancel rules
  including too_late_to_cancel at 47 hours and finance notified for a paid
  cancel.
- online link: present for confirmed before the end, absent for
  pending_payment and after ends_at.
- check-in: checked_in writes attendance once; second scan
  already_checked_in; pending_payment ticket not_confirmed; other event's
  ticket wrong_event; "DCAB-TICKET:" prefix accepted; member role 403.
- training: enrol free and paid; course_full; complete awards points and
  issues one training certificate; second complete refused; cpd totals.
- certificates: bulk issue only for checked-in users, idempotent on second
  run; membership certificate once; PDF starts with %PDF- and is stored once;
  revoke by admin, content_editor 403; revoked shows is_valid false.
- admin: cancel event notifies all and cancels open invoices; registrations
  CSV with audit row; promote waitlisted respects capacity.
- job: 25-hour-old pending registration and its invoice cancelled; 2-hour-old
  untouched; paid ones untouched.
- overview: /me/member includes next_event.
All earlier backend tests must still pass.

Acceptance criteria
- pytest passes everything; counts of events, event_registrations,
  event_attendance, training_courses, training_enrolments, certificates,
  invoices, notifications, outbound_messages and audit_logs are unchanged
  after the run; nothing new in the real STORAGE_ROOT.
- On the dev server with the sample data: /api/v1/events?when=upcoming and
  /api/v1/events/featured return sample events; a sample certificate's code
  verifies.

Assumptions
- BE-06 is complete.
- Paid registrations can be cancelled up to 48 hours before the start;
  refunds are done by finance with BE-06.
- Guests can register only for free public events.
- The cancel-unpaid-registrations job is run by hand until the deployment
  step adds a schedule.
