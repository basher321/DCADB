# BE-15 Apply online: a flow people can finish

Why: the owner reported (2026-11-30) that the member apply process is hard to
use: people could not become members, the eligibility step "goes but does not
work", and the application form fails. On live, an applicant who failed the
check (only a photo uploaded) was locked: the form treated eligibility_failed
as read-only although the API allows edits, and the reason was never shown.

Scope: api/app/services/eligibility.py, api/app/services/application_service.py,
api/app/api/applications.py, api/app/schemas/applications.py,
api/app/api/membership_public.py; web/src/app/apply/wizard.tsx,
web/src/lib/api.ts; tests api/tests/test_apply_flow.py, test_categories.py.
No migration, no new package.

Contract
1. Documents checked on submit are the membership type's
   required_document_kinds (set by admins), not a fixed list per code.
   Field rules are unchanged: full name, city, division; profession and
   organization for professional and life; life needs 10 years.
2. GET /v1/applications/{id}/eligibility (owner only, other people 404)
   returns {"missing": [...], "required_documents": [...]} and changes
   nothing. Submit runs the same check.
3. /v1/membership/categories adds required_document_kinds.
4. Apply page:
   - eligibility_failed is editable; it opens on the check step with the
     missing list and buttons to edit the form or upload documents;
   - the form marks required fields and checks them before saving; API
     errors name the field;
   - the documents step lists what the type needs with ticks, picks the next
     needed kind, and lets the applicant remove a document not yet accepted;
     a rejected document shows the admin's note;
   - Submit appears when nothing is missing;
   - a free type says "No payment needed";
   - a rejected or withdrawn applicant can start a new application.

Tests: checklist read-only and 404 for others; admin-set documents decide
eligibility; eligibility_failed can be edited and resubmitted; public
categories carry required_document_kinds. Regression: full API suite.
