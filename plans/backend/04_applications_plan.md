# Plan: BE-04 Membership applications, documents and approval
(specs/backend/04_applications.md)

Written 2026-11-26 from CLAUDE.md, specs/db/03_membership.md,
specs/db/03b_membership_ext.md, specs/db/05_finance.md and the BE-04 spec,
checked against the staging columns. Host mapping as in the BE-02/BE-03
plans: backend/ -> api/, /api/v1 -> /v1, tests via python tools/test_api.py.

## 0. Where the spec meets the real schema (adaptations)

| Spec | Database / here |
|---|---|
| display_order, billing | sort_order, billing_period (annual -> "yearly", one_time) |
| organization | membership_applications.organization_name / members.organization_name |
| doc_type certificate, employment_letter | document kinds academic_certificate, employment_proof (DB-03 list); doc_type takes the DB kind names |
| application_no from next_number('application:YYYY') | the column DEFAULT does exactly that (DB-03b) |
| INV- number | invoices.invoice_no DEFAULT next_doc_no('INV','invoice',5) |
| member_no from next_number('member:YYYY') | dcab.next_member_no(year) (DB-03b: next_number refuses member: scopes so there is one member counter) |
| members.verify_code random_code(16) A-Z2-7 | member_id_cards.verify_code, CHECK 22..64 of [A-Za-z0-9_-]: random_code(22) in A-Z2-7 on one active card |
| reject from any open status | not from draft: the DB CHECK needs submitted_at for rejected; a draft is withdrawn instead (409 invalid_status) |
| STORAGE_ROOT in .env | server env from tools/deploy_api.py: /home/dcenter/dcab_files/live (live app), tests set /home/dcenter/dcab_files/staging and then a pytest tmp_path |
| "marking the invoice paid in SQL" | invoices_guard only lets a posted payment mark an invoice paid, so tests insert a posted cash payment (verified_by, verified_at), which pays the invoice through the DB trigger |

## 1. Files

1. api/requirements.txt: pillow==13.0.0, python-multipart==0.0.34.
2. api/app/core/storage.py (new) - configure(path) validates STORAGE_ROOT
   (absolute, exists, directory, writable, not inside the API folder or the
   repository); save_upload(fileobj, folder_key, max_bytes) -> StoredFile;
   path_for(key); sniff + clean; set_root_for_tests(path).
3. api/app/core/numbers.py (new) - next_member_no(db, year), dhaka_today(),
   random_code(n) (A-Z2-7 via secrets).
4. api/app/services/eligibility.py (new) - check(category_code, fields,
   documents) -> list of plain messages; no SQL.
5. api/app/services/notify.py (new) - notify(db, user_id, kind, title, body,
   link_url, template, subject): notifications row + queued email with
   notification_id, one call, caller commits.
6. api/app/services/application_service.py (new) - create, get_mine,
   update, add_document, remove_document, submit, withdraw; ownership check
   (404); application_out().
7. api/app/services/approval_service.py (new) - review_document,
   request_correction, reject, approve, mark_application_paid, valid_until_for().
8. api/app/api/membership_public.py, applications.py,
   admin_applications.py, files.py (new) - routes.
9. api/app/schemas/applications.py (new) - CategoryOut, ApplicationIn,
   ApplicationPatch, DocumentOut, InvoiceSummary, ApplicationOut,
   QueueRow, QueuePage, AdminApplicationOut, ReviewIn, NoteIn,
   ApproveIn, ApproveOut.
10. api/tests/test_categories.py, test_storage.py,
    test_applications_applicant.py, test_applications_admin.py,
    test_approval.py (new).
11. api/.env.example: STORAGE_ROOT, UPLOAD_MAX_BYTES=5242880.
12. api/app/main.py: include four routers; storage.configure at start-up
    when PG_DB is set (wiring).

Outside the Scope list, needed here (flagged):
13. api/app/services/outbox.py: queue_email gets optional notification_id
    (one more column in the INSERT).
14. api/tests/conftest.py: autouse fixture pointing storage at tmp_path.
15. api/tests/run_server_tests.py: STORAGE_ROOT=/home/dcenter/dcab_files/staging,
    UPLOAD_MAX_BYTES.
16. tools/deploy_api.py: STORAGE_ROOT=/home/dcenter/dcab_files/live,
    UPLOAD_MAX_BYTES.
17. Folders /home/dcenter/dcab_files/{staging,live}, mode 750, made through
    the cPanel API (owner approved 2026-11-26).

## 2. Packages
- pillow==13.0.0: open, verify and re-save JPEG/PNG without metadata.
- python-multipart==0.0.34: FastAPI needs it for multipart/form-data
  (UploadFile, Form).

## 3. Storage
Save (save_upload):
1. folder = root / private/applications/<application uuid>; created with
   mode 0750 (and chmod, since umask may narrow it).
2. tmp1 = NamedTemporaryFile(dir=folder, prefix=".upload-", delete=False);
   copy the upload in 64 KiB chunks, counting bytes; above max_bytes: close,
   remove tmp1 (the file this call made) and raise 413 file_too_large.
3. Sniff tmp1 by content only: %PDF- header -> PDF check (name escapes like
   #4A decoded, then reject /JavaScript, /JS, /Launch, /EmbeddedFile as
   whole names) -> application/pdf; else Pillow open + verify, format JPEG
   or PNG only, pixel limit 40 MP (decompression bomb -> 415) -> image;
   anything else 415 unsupported_file (tmp1 removed).
4. Images: reopen, apply EXIF orientation, thumbnail to 4000 px, save to
   tmp2 in the same folder in the same format with no exif, no icc text
   chunks or comments; tmp1 removed. PDF: tmp1 is the file.
5. sha256 and size are computed from the final temp file; then os.replace
   to <uuid4>.<pdf|jpg|png>; chmod 0640.
6. Any exception after step 2 removes only the temp files this call made
   (try/finally keeps a list of its own temp paths). Nothing else is ever
   removed; storage has no delete function.
Read (path_for): key must match ^[a-z0-9][a-z0-9/_.-]*$, length <= 300,
no "..", not absolute; path = (root / key).resolve() must be inside
root.resolve(); else ValueError (-> 404 at the route).
Note: FastAPI/python-multipart may spool a large upload to the system temp
folder first; that copy is deleted by the framework when the request ends.

## 4. Routes (SQL in order, locks, codes, notification/email, audit)
All application rows are read with ownership in the WHERE clause
(applicant_user_id = :me); not found -> 404 not_found.

Public
- GET /v1/membership/categories: SELECT active categories ORDER BY
  sort_order. 200.

Applicant (require_user: signed in, status active; else 401)
- POST /v1/applications: SELECT category WHERE code AND is_active (none ->
  422 invalid_category); SELECT open application of the user (exists -> 409
  application_exists {id}); INSERT membership_applications (fee and number
  from DB defaults/trigger) RETURNING; audit application.created; commit;
  201. A unique_violation from a parallel request also -> 409.
- GET /v1/applications/mine: open one, else latest; documents (not
  replaced), live invoice. 404 if none.
- PATCH /v1/applications/{id}: SELECT ... FOR UPDATE; status must be draft,
  correction_requested or eligibility_failed (409 not_editable);
  category_code -> active category (422) and fee_poisha re-copied; UPDATE;
  audit application.updated; commit; 200.
- POST .../documents (multipart doc_type, file): FOR UPDATE; editable
  (409); count non-replaced < 10 (409 too_many_documents); storage save
  (413/415); INSERT application_documents; audit
  application.document_uploaded; commit; 201 DocumentOut. If the INSERT
  fails, the stored file stays (storage never deletes; spec).
- POST .../documents/{doc_id}/remove: FOR UPDATE app; editable; UPDATE
  document SET status replaced WHERE id AND application_id AND status <>
  replaced (none -> 404); audit application.document_removed; commit; 200.
- POST .../submit: FOR UPDATE; status draft, correction_requested or
  eligibility_failed (else 409 not_editable); eligibility.check.
  Not eligible: UPDATE status eligibility_failed, eligibility_result
  not_eligible, checked_at, submitted_at = COALESCE(submitted_at, now())
  (DB CHECK); audit application.eligibility_failed; notify
  application.not_eligible; commit; then 422 not_eligible {missing: [...]}.
  Eligible: fee 0 -> under_review; fee > 0 -> look up a live invoice for
  the application (open -> payment_pending; paid -> under_review; none ->
  INSERT invoice application_fee, total = fee, created_by = user ->
  payment_pending). UPDATE status, submitted_at, eligibility fields,
  correction_note kept; audit application.submitted; notify
  application.submitted; commit; 200.
- POST .../withdraw: FOR UPDATE; status in draft, submitted,
  correction_requested, eligibility_failed, payment_pending (else 409
  not_withdrawable); UPDATE open invoice -> cancelled, cancel_reason
  "withdrawn"; UPDATE status withdrawn; audit application.withdrawn;
  commit; 200.

Admin (require_roles("admin"))
- GET /v1/admin/applications: statuses (default list) + q (ILIKE escaped on
  application_no, full_name, users.email); joins category, user, document
  counts, live invoice; ORDER BY submitted_at NULLS LAST, id; page/limit.
- GET /v1/admin/applications/{id}: detail + all documents + invoice + email.
- POST .../documents/{doc_id}/review: FOR UPDATE app (open, not draft ->
  else 409 invalid_status); UPDATE document (not replaced; else 404)
  status, reviewer, time, note; audit application.document_reviewed
  {status}; if rejected notify application.document_rejected; commit; 200.
- POST .../request-correction {note}: FOR UPDATE; from submitted,
  payment_pending, under_review (409 invalid_status); UPDATE status,
  correction_note; audit application.correction_requested; notify;
  commit; 200.
- POST .../reject {note}: FOR UPDATE; open and not draft (409); UPDATE open
  invoice cancelled "application rejected"; UPDATE status rejected,
  reviewer, time, decision_note; audit application.rejected; notify;
  commit; 200.
- POST .../approve {note?}: SELECT application FOR UPDATE (the second of two
  admins waits here and then sees approved -> 409 not_ready). Checks:
  status under_review; fee 0 or paid invoice; user not already a member
  (each -> 409 not_ready with reason). Then: UPDATE application approved,
  reviewer, time, decision_note; SELECT dcab.next_member_no(Dhaka year);
  photo key = newest accepted photo document; INSERT members; INSERT
  member_id_cards (random_code(22), valid_until); INSERT membership_periods
  (application, active, fee); notify application.approved (member number);
  audit application.approved and member.created; commit; 200.
- mark_application_paid(db, id): FOR UPDATE; status payment_pending and the
  invoice paid -> UPDATE under_review; audit application.payment_received
  (system actor); caller commits.
- GET /v1/files/application-documents/{doc_id}: owner or admin/super_admin,
  else 404; storage path; FileResponse with Content-Disposition attachment
  (filename doc-<application_no>-<kind>.<ext>), X-Content-Type-Options
  nosniff, Cache-Control no-store.

## 5. Status changes

| From | Action | To | Who |
|---|---|---|---|
| (none) | create | draft | applicant |
| draft, correction_requested, eligibility_failed | submit, not eligible | eligibility_failed | applicant |
| same | submit, eligible, fee > 0, invoice not paid | payment_pending | applicant |
| same | submit, eligible, fee 0 or invoice paid | under_review | applicant |
| payment_pending | invoice paid (mark_application_paid) | under_review | system (BE-06) |
| submitted, payment_pending, under_review | request correction | correction_requested | admin |
| any open except draft | reject | rejected | admin |
| draft, submitted, correction_requested, eligibility_failed, payment_pending | withdraw | withdrawn | applicant |
| under_review (fee paid or 0) | approve | approved | admin |

## 6. Commands run later
1. cPanel API: create /home/dcenter/dcab_files/staging and /live (0750).
2. python tools/deploy_api.py --env --pip: code + env (STORAGE_ROOT,
   UPLOAD_MAX_BYTES) + pillow and python-multipart into the app's own
   virtualenv; restarts the live API. Needs the owner's yes (guide step 6).
3. python tools/test_api.py: staging only, rolled back; files in a pytest
   tmp_path (removed by pytest, outside STORAGE_ROOT).
4. Row counts before/after (tools/remote_db.py sql staging) and a listing of
   /home/dcenter/dcab_files/staging before/after (cPanel file list).
5. git commit.

## 7. Coverage
Functional rules: fees only from membership_categories (DB trigger copies;
no amount in code, tests read fees from the table); one open application
(DB partial unique + 409); documents outside the project, sniffed, uuid
names, owner/admin download only; nothing deleted (replaced, withdrawn,
rejected, cancelled; storage has no delete); approval in one commit; every
state change audited and the applicant notified where action is needed.
Edge cases: exe as .pdf 415; 6 MB 413 + temp removed; PDF JavaScript 415;
JPEG GPS stripped; approve with open invoice 409; two admins -> row lock
and next_member_no counter lock; edit after submit 409 unless correction;
inactive category keeps the copied fee; other user's id 404.
Tests: each spec test group maps to the five test files (names in 1.10).
Acceptance: counts and storage listing unchanged (commands 3-4);
categories on live: GET https://api.dcaban.org/v1/membership/categories.

## 8. Review (2026-11-26)
Checked: files only under STORAGE_ROOT (resolve + inside check) and never
under the uploaded name; every applicant query filters by the signed-in
user, document download checks owner or admin; no fee amount in code;
approval's writes are one commit after one FOR UPDATE; member_no comes from
the locked counter (rolled back numbers are not used); every change writes
an audit row; no row or file is deleted (only our own temp files); only
the two spec packages; outside Scope items 13-17 flagged; tests write files
only to tmp_path and rows only in rolled-back transactions.
Gap fixed: reject of a draft is refused (DB CHECK) instead of failing with
a 500.
