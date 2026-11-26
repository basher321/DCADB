# DB-06 Events, training and certificates

Host adaptations (added 2026-11-26; these override the text below)
- Files: the migration is db/migrations/0011_events_training.sql (0006-0010
  were already used); tests stay in db/tests/06_events_training.
- No citext (PostgreSQL 10, no extensions): guest_email is text with the users
  email pattern; the per-event guest unique index is on lower(guest_email).
- storage_key rule as fixed in 0004 (pattern plus length <= 300, no '..').
- certificate_no defaults to dcab.next_doc_no('CERT', 'certificate', 5)
  (DB-05), i.e. next_number scope certificate:YYYY.
- members_only also requires that the member belongs to the registering user
  (members.user_id = user_id). The same check is used for members-only
  courses, with the error 'members only course'; a full course raises
  'course is full'.
- A status change from waitlisted/cancelled to confirmed/pending_payment is
  capacity-checked; a change between confirmed and pending_payment is not
  (lowering capacity never evicts existing registrations).
- Course seats count pending_payment, enrolled and completed enrolments.
- Trigger names carry 10/20/30 so they fire open -> members-only -> capacity.
- cPanel re-grants table rights (specs/db/03c_owner_guards.md): every new table
  gets _guard_truncate and _guard_owner_only (DELETE); the append-only
  triggers on event_attendance and certificates enforce "never changed"
  even though REVOKE UPDATE alone would not last. DELETE by the app fails
  with insufficient_privilege (guard) before the append-only error.
- The public views also expose created_at and updated_at (harmless; useful for
  caching). seats_left never goes below 0.
- Tests use TRUNCATE ... CASCADE in privilege checks. Acceptance lists the
  folders that exist here: 00_common (2), 01_foundation (6),
  02_users_auth_audit (9), 03_membership (12), 03b_membership_ext (12),
  04_committees_leadership (8), 05_finance (13), 06_events_training (14).
- The dry run shows 0001-0010 applied and 0011 pending.

Purpose
Store the association's events and training courses, who registered or
enrolled, who attended, the CPD points earned, and the certificates issued
(membership, training and attendance), and connect paid registrations and
enrolments to the invoices from DB-05. The backend later builds the public
Events and Training pages, the member portal Events and Certificates tabs,
public certificate checking, and the admin Event management module on these
tables.

Scope
Exactly these files, nothing else:
- db/migrations/0006_events_training.sql   six new tables, two new nullable
                                           columns on invoices, triggers,
                                           four views, indexes, grants.
- db/tests/06_events_training/t01..t14.sql fourteen SQL tests.
No change to any earlier migration or test file. No sample events or courses.
No change to existing invoice rows or to existing constraints on invoices
(only additions).

Contract
All objects live in schema dcab, owned by dcab_migrator, and follow CLAUDE.md
(uuid id, created_at, updated_at with dcab.set_updated_at() where the row can
change). Money is BIGINT poisha. The division list, storage_key rule and
sha256 rule are the same as in DB-03. A "code16" is text matching
'^[A-Z2-7]{16}$'; a "code10" is text matching '^[A-Z2-7]{10}$'.

1. events
   id                      uuid PK
   slug                    text NOT NULL UNIQUE, CHECK '^[a-z0-9-]{3,80}$'
   title                   text NOT NULL, CHECK length 3..160
   summary                 text NULL, CHECK length <= 300
   description             text NULL, CHECK length <= 10000
   kind                    text NOT NULL, CHECK in (agm, conference,
                           workshop, seminar, networking, webinar, meeting,
                           other)
   audience                text NOT NULL DEFAULT 'members_only', CHECK in
                           (members_only, public)
   mode                    text NOT NULL, CHECK in (in_person, online,
                           hybrid)
   venue_name              text NULL, CHECK length <= 160
   venue_address           text NULL, CHECK length <= 300
   city                    text NULL, CHECK length <= 80
   division                text NULL, division list
   online_url              text NULL, CHECK starts with 'https://' (shown
                           only to confirmed registrants)
   starts_at               timestamptz NOT NULL
   ends_at                 timestamptz NOT NULL
   registration_opens_at   timestamptz NULL
   registration_closes_at  timestamptz NULL
   capacity                integer NULL, CHECK > 0 (NULL = no limit)
   fee_member_poisha       bigint NOT NULL DEFAULT 0, CHECK >= 0
   fee_public_poisha       bigint NULL, CHECK >= 0
   cover_storage_key       text NULL, storage_key rule
   is_featured             boolean NOT NULL DEFAULT false
   status                  text NOT NULL DEFAULT 'draft', CHECK in (draft,
                           published, cancelled, completed)
   published_at            timestamptz NULL
   cancelled_at            timestamptz NULL
   cancel_reason           text NULL, CHECK length <= 300
   created_by              uuid NULL FK users(id), indexed
   updated_by              uuid NULL FK users(id), indexed
   created_at, updated_at (trigger)
   CHECK (ends_at > starts_at)
   CHECK (registration_closes_at IS NULL OR registration_opens_at IS NULL OR
          registration_closes_at > registration_opens_at)
   CHECK (mode = 'online' OR venue_name IS NOT NULL)
   CHECK (mode = 'in_person' OR online_url IS NOT NULL)
   CHECK ((audience = 'public') = (fee_public_poisha IS NOT NULL))
   CHECK (status = 'draft' OR published_at IS NOT NULL)
   CHECK ((status = 'cancelled') = (cancelled_at IS NOT NULL))
   Indexes: (status, starts_at), (is_featured, starts_at) WHERE status =
   'published'.

2. event_registrations
   id            uuid PK
   event_id      uuid NOT NULL FK events(id), indexed
   user_id       uuid NULL FK users(id), indexed
   member_id     uuid NULL FK members(id), indexed
   guest_name    text NULL, CHECK length 2..120
   guest_email   citext NULL, CHECK same email pattern as users
   guest_phone   text NULL, CHECK '^\+8801[3-9][0-9]{8}$'
   ticket_code   text NOT NULL UNIQUE, code10 (put in the check-in QR)
   status        text NOT NULL, CHECK in (pending_payment, confirmed,
                 waitlisted, cancelled)
   fee_poisha    bigint NOT NULL, CHECK >= 0 (price at the moment of
                 registering)
   confirmed_at  timestamptz NULL
   cancelled_at  timestamptz NULL
   created_at, updated_at (trigger)
   CHECK (user_id IS NOT NULL OR (guest_name IS NOT NULL AND guest_email IS
          NOT NULL))
   CHECK ((status = 'confirmed') = (confirmed_at IS NOT NULL))
   CHECK ((status = 'cancelled') = (cancelled_at IS NOT NULL))
   Partial UNIQUE index on (event_id, user_id) WHERE status <> 'cancelled'
   AND user_id IS NOT NULL.
   Partial UNIQUE index on (event_id, guest_email) WHERE status <>
   'cancelled' AND guest_email IS NOT NULL.
   Index: (event_id, status).

3. event_attendance
   id               uuid PK
   registration_id  uuid NOT NULL UNIQUE FK event_registrations(id)
   checked_in_at    timestamptz NOT NULL DEFAULT now()
   checked_in_by    uuid NULL FK users(id), indexed
   method           text NOT NULL, CHECK in (qr_scan, manual)
   created_at

4. training_courses
   id                 uuid PK
   slug               text NOT NULL UNIQUE, CHECK '^[a-z0-9-]{3,80}$'
   title              text NOT NULL, CHECK length 3..160
   summary            text NULL, CHECK length <= 300
   description        text NULL, CHECK length <= 10000
   cpd_points         integer NOT NULL DEFAULT 0, CHECK 0..100
   duration_text      text NULL, CHECK length <= 40 (for example "6 weeks")
   mode               text NOT NULL, CHECK in (in_person, online, hybrid)
   starts_on          date NULL
   ends_on            date NULL, CHECK ends_on >= starts_on
   capacity           integer NULL, CHECK > 0
   fee_member_poisha  bigint NOT NULL DEFAULT 0, CHECK >= 0
   fee_public_poisha  bigint NULL, CHECK >= 0 (NULL = members only)
   cover_storage_key  text NULL, storage_key rule
   status             text NOT NULL DEFAULT 'draft', CHECK in (draft,
                      published, cancelled, completed)
   published_at       timestamptz NULL
   created_by         uuid NULL FK users(id), indexed
   created_at, updated_at (trigger)
   CHECK (status = 'draft' OR published_at IS NOT NULL)
   Index: (status, starts_on).

5. training_enrolments
   id                  uuid PK
   course_id           uuid NOT NULL FK training_courses(id), indexed
   user_id             uuid NOT NULL FK users(id), indexed
   member_id           uuid NULL FK members(id), indexed
   status              text NOT NULL, CHECK in (pending_payment, enrolled,
                       completed, withdrawn, failed)
   fee_poisha          bigint NOT NULL, CHECK >= 0
   enrolled_at         timestamptz NULL
   completed_at        timestamptz NULL
   cpd_points_awarded  integer NOT NULL DEFAULT 0, CHECK 0..100
   created_at, updated_at (trigger)
   CHECK ((status = 'completed') = (completed_at IS NOT NULL))
   CHECK (status = 'completed' OR cpd_points_awarded = 0)
   Partial UNIQUE index on (course_id, user_id) WHERE status NOT IN
   ('withdrawn', 'failed').
   Index: (user_id, completed_at).

6. certificates
   id                    uuid PK
   certificate_no        text NOT NULL UNIQUE, CHECK
                         '^CERT-[0-9]{4}-[0-9]{5,}$' (number from
                         next_number scope certificate:YYYY)
   verify_code           text NOT NULL UNIQUE, code16
   kind                  text NOT NULL, CHECK in (membership, training,
                         event_attendance)
   user_id               uuid NOT NULL FK users(id), indexed
   member_id             uuid NULL FK members(id), indexed
   membership_period_id  uuid NULL FK membership_periods(id), indexed
   enrolment_id          uuid NULL FK training_enrolments(id), indexed
   registration_id       uuid NULL FK event_registrations(id), indexed
   title                 text NOT NULL, CHECK length 3..200
   recipient_name        text NOT NULL, CHECK length 2..120 (name as
                         printed)
   issued_on             date NOT NULL
   pdf_storage_key       text NULL, storage_key rule
   pdf_sha256            text NULL, sha256 rule
   status                text NOT NULL DEFAULT 'valid', CHECK in (valid,
                         revoked)
   revoked_at            timestamptz NULL
   revoke_reason         text NULL, CHECK length <= 300
   created_at, updated_at (trigger)
   CHECK (kind <> 'membership' OR membership_period_id IS NOT NULL)
   CHECK (kind <> 'training' OR enrolment_id IS NOT NULL)
   CHECK (kind <> 'event_attendance' OR registration_id IS NOT NULL)
   CHECK ((status = 'revoked') = (revoked_at IS NOT NULL AND revoke_reason IS
          NOT NULL))
   CHECK ((pdf_storage_key IS NULL) = (pdf_sha256 IS NULL))
   Partial UNIQUE indexes WHERE status = 'valid' on membership_period_id, on
   enrolment_id, and on registration_id: one valid certificate per source.

7. Additions to invoices (from DB-05)
   ALTER TABLE invoices ADD COLUMN event_registration_id uuid NULL, and ADD
   COLUMN training_enrolment_id uuid NULL. Each gets a foreign key added NOT
   VALID and then VALIDATED in the same migration, and an index.
   New CHECK constraints, added NOT VALID then VALIDATED:
     purpose <> 'event_fee' OR event_registration_id IS NOT NULL
     purpose <> 'training_fee' OR training_enrolment_id IS NOT NULL
   Partial UNIQUE index on each new column WHERE status IN (open, paid).
   Nothing existing on invoices is renamed, removed or changed.

Triggers
- event_capacity BEFORE INSERT OR UPDATE OF status ON event_registrations:
  when NEW.status is confirmed or pending_payment and the event has a
  capacity, lock the event row (SELECT ... FOR UPDATE), count the event's
  registrations in confirmed or pending_payment (excluding this row), and
  raise 'event is full' if the count has reached capacity. The backend then
  offers waitlisted instead.
- registration_open BEFORE INSERT ON event_registrations: the event must be
  published, not yet ended, and now() must be inside the registration window
  when one is set; otherwise raise 'registration is closed'.
- members_only BEFORE INSERT ON event_registrations: when the event audience
  is members_only, member_id must be set and that member must be active;
  otherwise raise 'members only event'.
- The same capacity and members-only rules apply to training_enrolments
  (capacity on training_courses; members-only when fee_public_poisha is
  NULL).
- append_only BEFORE UPDATE OR DELETE ON event_attendance; BEFORE DELETE ON
  certificates: raise '<table> is append-only'. On certificates, an UPDATE
  may only fill the pdf fields when they were NULL, or set status from valid
  to revoked with revoked_at and revoke_reason; anything else raises an
  error.

Views
8. event_public_v      published and completed events; never online_url,
                       created_by or updated_by; adds seats_left (NULL when
                       no capacity).
9. course_public_v     published and completed courses; adds seats_left.
10. certificate_verification_v  verify_code, certificate_no, kind, title,
                       recipient_name, issued_on, status, is_valid (status
                       valid). Never user_id or member_id.
11. cpd_summary_v      user_id, year (Asia/Dhaka, of completed_at),
                       courses_completed, cpd_points.

Grants
- Default privileges give dcab_app SELECT, INSERT, UPDATE. No DELETE on any
  table in this step.
- REVOKE UPDATE ON event_attendance FROM dcab_app.
- dcab_app has SELECT on the four views.

Functional rules
- An event never has more confirmed plus pending_payment registrations than
  its capacity, even when people register at the same moment.
- A person registers once per event and enrols once per course (until they
  cancel or withdraw).
- Guests can register only for public events; members-only events need an
  active member.
- The price is fixed when a person registers or enrols; later price changes
  do not touch existing rows.
- A paid registration or enrolment starts as pending_payment, gets an invoice
  (purpose event_fee or training_fee) and becomes confirmed or enrolled when
  that invoice is paid. A free one is confirmed or enrolled straight away.
- Check-in happens once per registration and is never changed or deleted.
- CPD points are earned only by completing a course.
- Certificates are never deleted. A wrong certificate is revoked with a
  reason; the public check then shows it as not valid.
- The online meeting link is shown only to confirmed registrants, never in a
  public view.

Edge cases
- Last seat taken by two people at once: one succeeds, the other gets 'event
  is full'.
- Capacity lowered below the current count by the admin: existing
  registrations stay; new ones are refused.
- Registration after registration_closes_at or after the event ended:
  refused.
- Cancelled registration frees its seat; the person may register again.
- Suspended member registering for a members-only event: refused.
- Guest registering with the same email twice: unique_violation.
- Course completed with cpd_points_awarded but status still enrolled:
  rejected by CHECK.
- Second valid certificate for the same enrolment: unique_violation; after
  revoking the first, a corrected one may be issued.
- Adding the new invoice constraints when invoices already has rows: NOT VALID
  then VALIDATE keeps the lock short; existing rows have purpose values that
  already satisfy them.

Non-functional rules
- Additive only: new tables, and only new nullable columns, indexes and
  constraints on invoices.
- Applied only by db/migrate.sh, with backup, one transaction, 5s lock and
  60s statement timeouts.
- Fast with 2,000 events, 100,000 registrations, 500 courses, 20,000
  enrolments and 50,000 certificates: upcoming events list, featured events
  on the home page, one event's registrations, a member's event history, a
  member's certificates, certificate check by verify_code and the CPD summary
  each use an index.
- Plain ASCII, LF line endings, no byte-order mark.

Tests (db/tests/06_events_training)
First line "-- run_as: app" or "-- run_as: migrator". Each prints OK and its
name when it passes, raises an error naming the test when it fails, and wraps
every write in BEGIN ... ROLLBACK. Tests create their own users, members,
events and courses inside the transaction.
- t01 (app)  the six tables and four views exist with exactly the columns in
             the Contract, and invoices has the two new columns.
- t02 (app)  event CHECKs reject: ends before starts, in_person without venue,
             online without online_url, public without fee_public_poisha,
             published without published_at, kind 'party'.
- t03 (app)  capacity 2: two registrations succeed, the third fails with
             'event is full'; after cancelling one, a new one succeeds.
- t04 (app)  registration for a draft event, an ended event, and after
             registration_closes_at each fail with 'registration is closed'.
- t05 (app)  members_only event: guest registration fails; suspended member
             fails; active member succeeds. Public event: guest succeeds.
- t06 (app)  same user twice on one event fails; same guest email twice
             fails; after cancelling, re-registering succeeds.
- t07 (app)  check-in once succeeds; a second check-in for the same
             registration fails; UPDATE of a check-in fails.
- t08 (app)  enrolment: duplicate fails; course capacity is enforced;
             cpd_points_awarded on a non-completed enrolment fails;
             cpd_summary_v sums points of completed courses only.
- t09 (app)  invoice with purpose event_fee and no event_registration_id
             fails; with it succeeds; a second open invoice for the same
             registration fails.
- t10 (app)  certificate CHECKs reject: training kind without enrolment_id,
             revoked without reason, pdf key without sha256, verify_code
             'abc'.
- t11 (app)  second valid certificate for one enrolment fails; revoke then
             re-issue succeeds; certificate_verification_v shows the revoked
             one is_valid false and has no user_id column.
- t12 (app)  certificate UPDATE of title fails; DELETE fails; filling pdf
             fields once succeeds.
- t13 (app)  event_public_v has no online_url column and hides drafts;
             seats_left is correct for an event with capacity 10 and 3
             confirmed.
- t14 (app)  with enable_seqscan off, EXPLAIN of: upcoming published events by
             starts_at, featured events, registrations of one event by
             status, a user's certificates, certificate by verify_code - each
             plan uses an index.
Regression: all earlier test folders must still pass, including the
00_common foreign key index test and DB-05 t02 (money columns).

Acceptance criteria
- bash db/migrate.sh --dry-run shows 0001 to 0005 applied, 0006 pending, and
  changes nothing.
- bash db/migrate.sh writes a backup and applies 0006. A second run applies
  nothing.
- All test folders pass: 00_common (1), 01_foundation (6),
  02_users_auth_audit (9), 03_membership (12), 04_committees_leadership (10),
  05_finance (14), 06_events_training (14).
- After the tests: 0 events, 0 registrations, 0 courses, 0 enrolments, 0
  certificates.
- 0005_finance.sql is unchanged (the runner's checksum check passes).

Assumptions
- DB-01 to DB-05 are applied and committed.
- Waitlisted people are moved up by staff or by the backend, not by the
  database.
- Ticket codes and verify codes are generated randomly by the backend.
- Certificate PDFs are made and stored by the backend; only their key and
  hash are here.
