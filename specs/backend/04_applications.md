# BE-04 Membership applications, documents and approval

Purpose
Let a signed-in person apply for membership online (form, documents,
automatic eligibility check, invoice for the fee) and let admins review,
correct, reject or approve applications, creating the member on approval,
using the DB-03, DB-05 and DB-08 tables. This builds the public fee list,
Apply online and the admin Applications queue.

Scope
Exactly these files and changes, nothing else:
- backend/requirements.txt: add pillow and python-multipart, pinned with ==.
- backend/app/core/storage.py          save, open and check files under
                                       STORAGE_ROOT.
- backend/app/core/numbers.py          next_number() wrapper and formatting
                                       of APP-, INV-, DCAB- numbers;
                                       random_code(16) in A-Z2-7.
- backend/app/services/application_service.py, eligibility.py,
  approval_service.py, notify.py (notification + queued email in one call)
- backend/app/api/membership_public.py, applications.py,
  admin_applications.py, files.py
- backend/app/schemas/applications.py
- backend/tests/test_categories.py, test_applications_*.py,
  test_storage.py, test_approval.py
- Additions to .env.example: STORAGE_ROOT, UPLOAD_MAX_BYTES (5242880).
- main.py wiring only.
No payment collection (BE-06), no member portal, directory, QR or renewals
(BE-05), no frontend, no database change.

Contract
1. Storage (app/core/storage.py)
   - STORAGE_ROOT must exist, be absolute, be outside the project folder and
     be writable; otherwise the app refuses to start.
   - Keys: private/applications/<application_id>/<uuid>.<ext> for
     documents; public/... is reserved for later steps. Keys never contain
     the uploaded file name.
   - Writing: stream to a temp file in the same folder while counting bytes
     and computing sha256; stop at UPLOAD_MAX_BYTES with 413 code
     file_too_large; then os.replace into place. Files 0640, folders 0750.
   - Type check by content: PDF must start with %PDF- and must not contain
     /JavaScript, /JS, /Launch or /EmbeddedFile; JPEG and PNG must open with
     Pillow. Anything else: 415 code unsupported_file. The declared
     content type and extension are ignored.
   - Images are re-saved by Pillow (same format, EXIF and other metadata
     removed, longest side at most 4000 px); size, sha256, width and height
     are taken from the saved file.
   - Paths are always built from the key and checked to stay inside
     STORAGE_ROOT (no .. or absolute parts).
   - Storage never deletes a file in this step.
2. Public
   GET /api/v1/membership/categories - active categories by display_order:
   {code, name, description, eligibility_note, billing, fee_poisha,
   fee_display ("৳2,000"), benefits, has_voting_rights}.
3. Applicant routes (require_user; the user must be active)
   POST /api/v1/applications {category_code, full_name, profession?,
     organization?, designation?, city?, division?, experience_years?,
     education?}
     - One open application per person: 409 code application_exists with
       its id.
     - Category must be active: 422 code invalid_category.
     - Creates draft with application_no APP-YYYY-NNNNN from
       next_number('application:YYYY') (Dhaka year) and fee_poisha copied
       from the category. Audit application.created. 201 ApplicationOut.
   GET  /api/v1/applications/mine - the open application, or the latest
     closed one, with documents and invoice summary; 404 if none.
   PATCH /api/v1/applications/{id} - same fields (category_code too, which
     re-copies the fee); only when status is draft, correction_requested or
     eligibility_failed; otherwise 409 code not_editable.
   POST /api/v1/applications/{id}/documents (multipart: doc_type, file) -
     same editable statuses; at most 10 documents not replaced; stores the
     file, inserts application_documents. 201 DocumentOut (no storage
     key).
   POST /api/v1/applications/{id}/documents/{doc_id}/remove - marks it
     replaced (editable statuses only). 200.
   POST /api/v1/applications/{id}/submit
     - Runs the eligibility check (rule 4). Not eligible: status
       eligibility_failed, eligibility_result not_eligible, 422 code
       not_eligible with details listing each missing item in plain words.
     - Eligible and fee > 0: status payment_pending, submitted_at,
       eligibility fields set, and an open invoice (purpose application_fee,
       INV-YYYY-NNNNN, total = fee). Fee 0: status under_review, no invoice.
     - Audit application.submitted. Notification + queued email
       application.submitted. 200 ApplicationOut.
   POST /api/v1/applications/{id}/withdraw - any open status except
     under_review; cancels an open invoice with reason "withdrawn". Audit
     application.withdrawn. 200.
   Every applicant route checks the application belongs to the signed-in
   user; otherwise 404 not_found (never 403, so ids cannot be probed).
4. Eligibility rules (app/services/eligibility.py; pure function, no SQL)
   - All categories: full_name, city, division, and documents national_id
     and photo (not replaced, not rejected).
   - student: a student_id document.
   - general: nothing more.
   - professional: profession, organization, and a certificate or
     employment_letter document.
   - life: as professional, plus experience_years >= 10.
   Each missing item has a plain message, for example "Upload a photo of
   your national ID card."
5. Admin routes (require_roles("admin"))
   GET  /api/v1/admin/applications?status=&q=&page=&limit= - default
     statuses submitted, payment_pending, under_review, correction_requested;
     ordered by submitted_at; q matches application_no, full_name or email.
     Each row: id, application_no, full_name, category name, status,
     submitted_at, documents "3 of 3", payment "Payment verified" /
     "Payment pending" / "No fee".
   GET  /api/v1/admin/applications/{id} - full detail with documents and
     invoice.
   POST /api/v1/admin/applications/{id}/documents/{doc_id}/review
     {status: accepted|rejected, note?} - note required when rejected.
     Audit application.document_reviewed.
   POST /api/v1/admin/applications/{id}/request-correction {note} - from
     submitted, payment_pending or under_review; status
     correction_requested, correction_note; an open invoice stays as it is.
     Notification + email application.correction_requested. Audit.
   POST /api/v1/admin/applications/{id}/reject {note} - from any open
     status; status rejected, reviewed_by, reviewed_at, decision_note; open
     invoice cancelled with reason "application rejected" (a paid invoice is
     left for the refund process in BE-06). Notification + email. Audit
     application.rejected.
   POST /api/v1/admin/applications/{id}/approve {note?}
     - Only from under_review; and the application_fee invoice must be paid
       (or fee is 0). Otherwise 409 code not_ready with the reason.
     - Locks the application row; in one transaction: application approved
       with reviewed_by/at; members row (member_no DCAB-YYYY-NNNN from
       next_number('member:YYYY'), verify_code random_code(16), details
       copied from the application, photo key from the accepted photo
       document, joined_on today Dhaka, valid_until per rule 6, status
       active); membership_periods row (source application, status active,
       fee from the application); users.role unchanged (member); a
       notification and queued email application.approved with the member
       number. Audit application.approved and member.created.
     - Approving the same application twice: the second gets 409 not_ready.
     - 200 {application, member: {id, member_no}}.
   GET /api/v1/files/application-documents/{doc_id} - the applicant who
     owns it or an admin; streams the file with Content-Disposition
     attachment, X-Content-Type-Options nosniff, Cache-Control no-store.
6. Validity rule
   - one_time category: valid_until NULL, period_end NULL.
   - yearly: valid_until = 31 December of the approval year (Dhaka); if
     approved on or after 1 October, 31 December of the next year.
     period_start = joined_on, period_end = valid_until.
7. Payment hand-off (used by BE-06): approval_service exposes
   mark_application_paid(conn, application_id) which moves
   payment_pending -> under_review. Tests in this step call it directly
   after marking the invoice paid in SQL.

Functional rules
- Fees always come from membership_categories; the code never contains a
  fee amount.
- A person has one open application; it belongs only to them.
- Documents are stored outside the project, checked by content, never under
  their uploaded name, and downloadable only by the owner and admins.
- Nothing is deleted: documents are replaced, applications withdrawn or
  rejected, invoices cancelled.
- Approval is all-or-nothing: application, member, period, notification,
  email and audit commit together.
- Every state change writes an audit row and the applicant is told by a
  notification (and a queued email) when something needs their action.

Edge cases
- Upload of a .pdf file that is really an .exe: 415 unsupported_file.
- Upload of a 6 MB file: 413 file_too_large, nothing left on disk except no
  partial file (temp file removed by the same code that made it).
- PDF with JavaScript: 415.
- JPEG with GPS data: stored without it.
- Admin approves while the invoice is still open: 409 not_ready.
- Two admins approve at once: one succeeds, the other gets 409 not_ready
  (row lock); member_no is never used twice.
- Applicant edits after submitting: 409 not_editable, unless an admin asked
  for corrections.
- Category made inactive after a draft was created: submit still works with
  the copied fee; new drafts cannot pick it.
- Someone else's application id: 404.

Non-functional rules
- Upload of a 5 MB file finishes in under 3 seconds on the server.
- The admin queue answers in under 200 ms with the sample data.
- Plain UTF-8, LF line endings, no byte-order mark.

Tests (each inside a rolled-back transaction; files are written to a
temporary STORAGE_ROOT made by pytest's tmp_path, never the real folder)
- categories: four categories with fees from the table; fee_display
  correct; inactive category hidden.
- storage: PDF ok; fake PDF 415; PDF with /JavaScript 415; JPEG with EXIF
  GPS saved without EXIF; PNG ok; 6 MB 413 with no file left; key never
  contains the original name; a key with .. is refused.
- applications: create draft (APP- number, fee copied); second open 409;
  edit in draft ok; upload and remove documents; submit missing photo gives
  not_eligible with a plain message; submit complete general gives
  payment_pending and an open invoice for 100000; student fee 50000; life
  with 8 years experience not eligible; another user's id 404; withdraw
  cancels the invoice.
- admin: member 403 on every admin route; queue lists submitted ones in
  order; request-correction makes it editable again; reject with note
  cancels the open invoice; document review needs a note to reject.
- approval: not_ready while invoice open; after marking the invoice paid
  and calling mark_application_paid, approve creates member (DCAB-YYYY-NNNN,
  16-char verify code), active period with the right valid_until for a date
  in March and for a date in November, notification, outbox row and two
  audit rows; second approve 409; life category gives valid_until NULL.
- files: owner downloads with nosniff and attachment headers; another
  member gets 404; admin can download.
All earlier backend tests must still pass.

Acceptance criteria
- pytest passes everything; row counts of applications, documents, members,
  invoices, notifications, outbound_messages and audit_logs are unchanged
  after the run; nothing new under the real STORAGE_ROOT.
- On the dev server: GET /api/v1/membership/categories shows the four fees.

Assumptions
- BE-03 is complete. STORAGE_ROOT exists and is set in .env.
- Eligibility rules above are the starting rules; the admin cannot change
  them from the screen yet.
- Payment of the invoice is added in BE-06.
- Yearly memberships end on 31 December as described in rule 6.
