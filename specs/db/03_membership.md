# DB-03 Membership: categories, applications, documents, members, IDs

Host adaptations (added 2026-11-26; these override the text below)
- PostgreSQL regular expressions allow at most 255 repetitions, so the
  storage_key pattern '^[a-z0-9][a-z0-9/_.-]{0,299}$' could not run. The rule
  is kept as '^[a-z0-9][a-z0-9/_.-]*$' AND char_length <= 300 AND no '..',
  for application_documents.storage_key and members.photo_storage_key.
  0003 was already applied to staging, so the fix is its own migration:
  db/migrations/0004_membership_storage_key_fix.sql (part of DB-03).
- t03 also checks a 301-character storage_key is rejected.
- Found while testing DB-03: cPanel had granted ALL on the DB-01/DB-02 tables
  (and the ledger) to the group role named like the database (dcenter_staging,
  dcenter_dcab). dcenter_app is a member of that role, so it could DELETE and
  TRUNCATE users and write the ledger; 01_foundation/t06 and
  02_users_auth_audit/t06 failed on staging. Live had the same grants.
  db/migrations/0005_revoke_cpanel_group_grants.sql revokes them (role found
  with current_database(), so the same file works on staging and live), and
  db/tests/00_common/t02_no_group_grants.sql fails if cPanel adds them again.
  cPanel may re-grant when database users or privileges are changed in its
  panel: run 00_common after any such change and apply a new revoke if it fails.

Purpose
Store everything the membership journey on dcaban.org needs: the membership
categories and their fees (Types and fees page), online applications made
through the Apply wizard, the documents uploaded with them, the admin review
and decision, the approved members (member portal, member directory, admin
"Member database") and the digital QR ID cards issued to members. The backend
(built later) replaces web/src/lib/demo-store.ts with these tables.

Scope
Exactly these files, nothing else:
- db/migrations/0003_membership.sql      six new tables, their indexes,
                                         triggers, functions, grants and the
                                         four starting categories.
- db/tests/03_membership/t01..t12.sql    twelve SQL tests (section Tests).
- plans/db/03_membership.md              the implementation plan.
No change to 0001, 0002 or any DB-01/DB-02 file. No payment, invoice,
renewal-billing, committee, event or website-content tables (later specs).
No file bytes in the database: documents and photos live in file storage and
the database keeps only their storage key, size, type and sha256.
No user, application or member rows in the migration.

Contract
All tables live in schema dcab, owned by dcenter_migrator, and follow
CLAUDE.md (uuid id default dcab.gen_random_uuid(), created_at, updated_at with
dcab.set_updated_at() where the row can change). Money is a whole number of
poisha in a bigint column whose name ends in _poisha (1 taka = 100 poisha).
Every foreign key is ON DELETE RESTRICT: membership history is never removed
by deleting a parent.

Document kinds (one list, used by categories and documents):
  photo, national_id, passport, student_id, employment_proof,
  academic_certificate, trade_license, recommendation_letter, other

1. membership_categories  (Types and fees; managed by admins)
   id                       uuid PK
   code                     text NOT NULL UNIQUE, CHECK '^[a-z][a-z_]{1,39}$'
   name                     text NOT NULL UNIQUE, CHECK length 2..80
   description              text NULL, CHECK length <= 1000
   applicant_type           text NOT NULL DEFAULT 'individual',
                            CHECK in (individual, organization)
   fee_poisha               bigint NOT NULL, CHECK >= 0
   billing_period           text NOT NULL, CHECK in (annual, one_time)
   validity_months          integer NULL, CHECK 1..120
   required_document_kinds  text[] NOT NULL DEFAULT '{}', every element is a
                            document kind
   is_active                boolean NOT NULL DEFAULT true
   sort_order               integer NOT NULL DEFAULT 0
   created_at, updated_at (trigger)
   CHECK ((billing_period = 'one_time') = (validity_months IS NULL))
     (one_time = lifetime membership, no expiry; annual has a validity)

2. membership_applications  (Apply wizard -> admin review)
   id                   uuid PK
   applicant_user_id    uuid NOT NULL FK users(id), indexed
   category_id          uuid NOT NULL FK membership_categories(id), indexed
   status               text NOT NULL DEFAULT 'draft', CHECK in
                        (draft, submitted, under_review, changes_requested,
                         approved, rejected, withdrawn)
   full_name            text NOT NULL, CHECK length 2..120
   organization_name    text NULL, CHECK length 2..200
   designation          text NULL, CHECK length <= 120
   profession           text NULL, CHECK length <= 120
   city                 text NULL, CHECK length <= 80
   phone                text NULL, CHECK '^\+8801[3-9][0-9]{8}$'
   form_data            jsonb NOT NULL DEFAULT '{}', CHECK is a JSON object
                        (extra answers the form may add later)
   submitted_at         timestamptz NULL
   reviewed_by_user_id  uuid NULL FK users(id), indexed
   reviewed_at          timestamptz NULL
   decision_note        text NULL, CHECK length 1..1000
   created_at, updated_at (trigger)
   CHECK status draft            -> submitted_at IS NULL
   CHECK status submitted, under_review, changes_requested, approved,
         rejected                -> submitted_at IS NOT NULL
   CHECK status approved, rejected
                                 -> reviewed_by_user_id and reviewed_at set
   CHECK status rejected, changes_requested -> decision_note set
   Indexes: UNIQUE (applicant_user_id) WHERE status IN (draft, submitted,
   under_review, changes_requested)  -- one open application per person;
   (status, submitted_at) for the admin review queue.

3. application_documents  (files uploaded with an application)
   id                   uuid PK
   application_id       uuid NOT NULL FK membership_applications(id), indexed
   kind                 text NOT NULL, CHECK is a document kind
   storage_key          text NOT NULL UNIQUE,
                        CHECK '^[a-z0-9][a-z0-9/_.-]{0,299}$' and no '..'
   original_filename    text NOT NULL, CHECK length 1..255
   content_type         text NOT NULL, CHECK in
                        (application/pdf, image/jpeg, image/png)
   size_bytes           integer NOT NULL, CHECK 1..5242880 (5 MB)
   sha256               text NOT NULL, CHECK '^[0-9a-f]{64}$'
   status               text NOT NULL DEFAULT 'uploaded', CHECK in
                        (uploaded, accepted, rejected)
   uploaded_by_user_id  uuid NOT NULL FK users(id), indexed
   reviewed_by_user_id  uuid NULL FK users(id), indexed
   reviewed_at          timestamptz NULL
   review_note          text NULL, CHECK length 1..500
   created_at, updated_at (trigger)
   CHECK status accepted, rejected -> reviewed_by_user_id and reviewed_at set
   CHECK status rejected -> review_note set
   Trigger application_documents_guard_delete: a document can be deleted only
   while its application is draft or changes_requested; otherwise error
   'application_documents is locked'.

4. members  (approved members; directory and portal)
   id                   uuid PK
   member_no            text NOT NULL UNIQUE, CHECK '^DCAB-[0-9]{4}-[0-9]{4,}$'
                        (for example DCAB-2026-0142; never changes)
   user_id              uuid NOT NULL UNIQUE FK users(id) (one membership
                        per person)
   category_id          uuid NOT NULL FK membership_categories(id), indexed
   application_id       uuid NULL UNIQUE FK membership_applications(id)
                        (NULL for members imported from the old register)
   status               text NOT NULL DEFAULT 'active', CHECK in
                        (active, expired, suspended, terminated)
   display_name         text NOT NULL, CHECK length 2..120
   organization_name    text NULL, CHECK length 2..200
   designation          text NULL, CHECK length <= 120
   profession           text NULL, CHECK length <= 120
   city                 text NULL, CHECK length <= 80
   photo_storage_key    text NULL, same CHECK as storage_key
   joined_on            date NOT NULL DEFAULT current_date
   valid_until          date NULL (NULL = lifetime), CHECK >= joined_on
   directory_visible    boolean NOT NULL DEFAULT false
   approved_by_user_id  uuid NULL FK users(id), indexed
   status_note          text NULL, CHECK length 1..500
   terminated_at        timestamptz NULL
   created_at, updated_at (trigger)
   CHECK ((status = 'terminated') = (terminated_at IS NOT NULL))
   Indexes: status; valid_until (renewal reminders); directory search
   (lower(display_name) text_pattern_ops) WHERE directory_visible AND
   status = 'active'.
   Trigger members_keep_member_no: changing member_no raises
   'member_no cannot change'.

5. member_id_cards  (digital QR ID cards)
   id                 uuid PK
   member_id          uuid NOT NULL FK members(id), indexed
   verify_code        text NOT NULL UNIQUE, CHECK '^[A-Za-z0-9_-]{22,64}$'
                      (random code in the QR; the public page
                      dcaban.org/verify/<code> shows whether the card is valid;
                      never changes)
   status             text NOT NULL DEFAULT 'active', CHECK in
                      (active, replaced, revoked)
   issued_at          timestamptz NOT NULL DEFAULT now()
   valid_until        date NULL (NULL = lifetime)
   issued_by_user_id  uuid NULL FK users(id), indexed (NULL = system)
   revoked_at         timestamptz NULL
   revoke_reason      text NULL, CHECK length 1..500
   created_at, updated_at (trigger)
   CHECK ((status = 'active') = (revoked_at IS NULL))
   CHECK status revoked -> revoke_reason set
   Index: UNIQUE (member_id) WHERE status = 'active' (one live card per member).
   Trigger member_id_cards_keep_verify_code: changing verify_code raises
   'verify_code cannot change'.

6. member_number_counters  (gap-free member numbers per year)
   id           uuid PK
   year         integer NOT NULL UNIQUE, CHECK 2000..2100
   last_number  integer NOT NULL DEFAULT 0, CHECK >= 0
   created_at, updated_at (trigger)

Function dcab.next_member_no(p_year integer) RETURNS text
   Increments (or creates) the counter row for p_year and returns
   'DCAB-' || year || '-' || the number padded to at least 4 digits
   (0001 ... 9999, then 10000). The row lock serialises concurrent approvals;
   a rolled-back approval does not use up a number. EXECUTE granted to
   dcenter_app.

Starting categories (inserted by the migration; from web/src/lib/data.ts)
   code          name                 fee      billing   validity  documents
   student       Student              500 tk   annual    12        photo, national_id, student_id
   professional  Professional         2,000 tk annual    12        photo, national_id, employment_proof
   life          Life member          25,000tk one_time  NULL      photo, national_id, employment_proof
   general       General / Associate  1,000 tk annual    12        photo, national_id
   sort_order 1..4 in that order, all individual, all active.

Grants
- Default privileges give dcenter_app SELECT, INSERT, UPDATE on all six tables.
- application_documents: dcenter_app also gets DELETE (a draft's upload can be
  replaced), limited by the guard trigger.
- No DELETE or TRUNCATE for dcenter_app on any other table.
- EXECUTE on dcab.next_member_no(integer) to dcenter_app; the trigger
  functions are not executable by PUBLIC.

Functional rules
- A person has at most one open application (draft, submitted, under_review,
  changes_requested) and at most one member record.
- An application in review cannot lose its documents.
- Approval (backend, one transaction): set application approved with reviewer
  and time, call dcab.next_member_no(year), insert the member with
  application_id, insert one active member_id_card, write audit_logs
  'member.approved'. Rejection needs a decision_note.
- Member numbers and QR verify codes never change and are never reused; a lost
  card is marked replaced/revoked and a new card is issued.
- The directory shows only members with directory_visible and status active.
- Members are never deleted: they become expired, suspended or terminated.

Edge cases
- Second open application for the same user: unique_violation. After the first
  is rejected or withdrawn, a new one is allowed.
- Approved or rejected application with no reviewer: check_violation.
- Document of 6 MB, of type image/gif, or with storage_key '../x': rejected.
- Deleting a document of a submitted application: 'application_documents is
  locked'.
- Counter at 9999: next number is DCAB-<year>-10000 (not truncated).
- Second active ID card for one member: unique_violation.
- Deleting a category, user or application that is referenced: blocked
  (foreign_key_violation) even for dcenter_migrator.

Non-functional rules
- Additive only; applied by db/migrate.sh (backup first, one transaction, 5s
  lock / 60s statement timeouts), staging first, then --live.
- Indexed for about 10,000 members, 20,000 applications, 100,000 documents and
  cards: open application by user, admin queue by status, member by member_no,
  member by user, card by verify_code, directory name prefix search.
- Plain ASCII, LF line endings, no byte-order mark.

Tests (db/tests/03_membership)
- t01 (app)      the six tables have exactly the Contract columns and types.
- t02 (app)      the four starting categories exist with the codes, fees in
                 poisha, billing, validity and document kinds above.
- t03 (app)      CHECKs reject bad category code, negative fee, one_time with
                 validity, unknown document kind, bad application status, bad
                 phone, document 6 MB / image/gif / '../x' / bad sha256, bad
                 member_no, terminated without terminated_at, bad verify_code,
                 active card with revoked_at.
- t04 (app)      unique rules: one open application per user (new one allowed
                 after rejection), one member per user, member_no, one active
                 card per member, verify_code, category code.
- t05 (app)      application state CHECKs: draft with submitted_at, submitted
                 without submitted_at, approved without reviewer, rejected
                 without note; a correct approved row is accepted.
- t06 (app)      next_member_no: 2099 gives DCAB-2099-0001 then -0002; 2098
                 starts at 0001; counter 9999 gives DCAB-2099-10000.
- t07 (app)      app deletes a document of a draft application; deleting one
                 of a submitted application fails with
                 'application_documents is locked'.
- t08 (app)      updating member_no or verify_code fails with its message.
- t09 (app)      insufficient_privilege on DELETE from categories,
                 applications, members, id cards, counters, and TRUNCATE of
                 every new table.
- t10 (app)      updated_at changes on UPDATE of each of the six tables.
- t11 (app)      EXPLAIN with enable_seqscan off: open application by user,
                 submitted queue, member by member_no, member by user_id, card
                 by verify_code, directory prefix search each use an index.
- t12 (migrator) deleting a user with an application, and a category used by
                 an application, fails with foreign_key_violation.
- 00_common/t01_fk_indexes must still pass.
Regression: 01_foundation and 02_users_auth_audit must still pass.

Acceptance criteria
- bash db/migrate.sh --dry-run shows 0001, 0002 applied and 0003 pending.
- bash db/migrate.sh applies 0003 to staging; all of 00_common (1),
  01_foundation (6), 02_users_auth_audit (9) and 03_membership (12) pass.
- bash db/migrate.sh --live applies 0003 to dcenter_dcab; the live ledger has
  three rows and membership_categories has the four starting rows.
- No application, member or card rows remain in staging after the tests.

Assumptions
- DB-02 is applied (users, audit_logs exist).
- Payments for application and renewal fees are a later spec (DB-04 finance);
  it will reference membership_applications and members.
- Organization (corporate) membership categories can be added by admins as
  rows later; their fee is not yet decided, so none is seeded.
- File storage location (server folder or object store) is a backend decision;
  only the storage key is fixed here.
