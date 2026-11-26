# DB-03b Membership extensions: periods, upgrades, public views, numbering

Why a second spec
specs/db/03_membership.md (migrations 0003-0005) is applied on live. The
step-3 build guide (2026-11-26) asked for more: application numbers, a
generic gap-free counter, fee fixed per application, eligibility fields,
membership periods, upgrade requests and two public read-only views. Applied
migrations are never edited, so this spec adds those parts on top of DB-03
with one new migration. Nothing on live is dropped; only DB-03's own CHECKs,
one partial index and one trigger function are replaced (all tables are still
empty apart from the four categories).

Host adaptations (decided 2026-11-26; override the build guide)
- No pg_trgm on this host (PostgreSQL 10, no extensions): directory search
  uses the DB-03 prefix index members_directory_name_idx
  (lower(display_name) text_pattern_ops). "Contains" search ('%rahman%') is a
  sequential scan, fine for about 5,000 members.
- No db/seed/reference folder or load_reference.sh: the four categories were
  inserted by 0003 and their extra columns are filled by 0006. Admin edits
  after that are never overwritten, because migrations run only once.
- Keeps DB-03 names: billing_period (annual, one_time), sort_order,
  directory_visible (default false), display_name, organization_name,
  terminated (not archived) status, document kind list, and the QR
  verify_code on member_id_cards (one active card per member) instead of on
  members.
- Member numbers keep coming from dcab.next_member_no(year) (DB-03). The new
  dcab.next_number(scope) is for every other number; it refuses member:
  scopes so there is never a second member counter.
- Tables follow CLAUDE.md: number_sequences has a uuid id and a UNIQUE scope.

Scope
- db/migrations/0006_membership_ext.sql
- db/tests/03b_membership_ext/t01..t12.sql
- db/tests/03_membership/t01, t05, t11 updated for the new columns and status
  names (tests are not checksummed).
No change to 0001-0005. No payments, invoices or receipts (DB-05).

Contract (all in schema dcab)

1. number_sequences  (gap-free counters)
   id uuid PK; scope text NOT NULL UNIQUE, CHECK '^[a-z_]+:[0-9]{4}$' and not
   'member:%'; last_value integer NOT NULL DEFAULT 0, CHECK >= 0;
   created_at, updated_at (trigger).
   dcab.next_number(p_scope text) RETURNS integer: one INSERT ... ON CONFLICT
   (scope) DO UPDATE ... RETURNING. A rolled-back call uses no number.
   EXECUTE to dcenter_app.

2. membership_categories: new columns
   eligibility_note   text NULL, CHECK length <= 300
   benefits           jsonb NOT NULL DEFAULT '[]', CHECK is an array
   has_voting_rights  boolean NOT NULL DEFAULT false
   committee_eligible boolean NOT NULL DEFAULT false
   Starting values (from the Membership page, web/src/lib/data.ts):
     student       Directory listing; Digital ID; Event discounts
                   voting false, committee false
     general       Member portal access; Digital ID after approval;
                   Event registration; Listed in directory after admin approval
                   voting false, committee false
     professional  Everything in Student; Certificates; Committee eligibility;
                   Career network          voting false, committee true
     life          One-time payment; Voting rights; Priority support;
                   Lifetime ID             voting true, committee true
   eligibility_note = the category's current description.

3. membership_applications: new columns and rules
   application_no          text NOT NULL UNIQUE, CHECK
                           '^APP-[0-9]{4}-[0-9]{5}$'; DEFAULT
                           APP-<year in Asia/Dhaka>-<next_number
                           ('application:<year>') padded to 5>
   division                text NULL, CHECK in (dhaka, chattogram, rajshahi,
                           khulna, barishal, sylhet, rangpur, mymensingh)
   experience_years        integer NULL, CHECK 0..70
   education               text NULL, CHECK length <= 300
   fee_poisha              bigint NOT NULL, CHECK >= 0; when not given, a
                           BEFORE INSERT trigger copies the category's fee.
                           Later category fee changes never touch it.
   eligibility_result      text NULL, CHECK in (eligible, not_eligible)
   eligibility_checked_at  timestamptz NULL
   correction_note         text NULL, CHECK length 1..1000
   status list becomes: draft, submitted, correction_requested,
     eligibility_failed, payment_pending, under_review, approved, rejected,
     withdrawn (changes_requested is renamed correction_requested).
   CHECKs: draft or withdrawn, or submitted_at set; approved/rejected have
     reviewer and time (unchanged); rejected has decision_note;
     correction_requested has correction_note; eligibility_result and
     eligibility_checked_at are set together; eligibility_failed has
     eligibility_result not_eligible.
   One open application per person: partial UNIQUE (applicant_user_id) WHERE
     status NOT IN (approved, rejected, withdrawn).
   Documents can be deleted while the application is draft or
     correction_requested.

4. application_documents: status list adds replaced; a reviewer is required
   only for accepted and rejected.

5. members: new columns division (same list) and bio (text NULL, length
   <= 1000). Indexes (status, category_id) for the statistics bar, division.

6. membership_periods  (each paid year, or the life membership)
   id uuid PK; member_id FK members; category_id FK membership_categories,
   indexed; period_start date NOT NULL; period_end date NULL, CHECK
   >= period_start; fee_poisha bigint NOT NULL >= 0; source text CHECK in
   (application, renewal, upgrade, import); status text NOT NULL DEFAULT
   'pending_payment' CHECK in (pending_payment, active, cancelled);
   created_at, updated_at (trigger). UNIQUE (member_id, period_start).
   Trigger: period_end is NULL exactly when the category is one_time
   (check_violation otherwise).

7. membership_change_requests  ("Request upgrade")
   id uuid PK; member_id, from_category_id, to_category_id (FKs, indexed);
   status text NOT NULL DEFAULT 'requested' CHECK in (requested, approved,
   rejected, cancelled); note text NULL <= 500; decided_by FK users NULL,
   indexed; decided_at timestamptz NULL; created_at, updated_at (trigger).
   CHECK from <> to; CHECK approved/rejected have decided_by and decided_at.
   Partial UNIQUE (member_id) WHERE status = 'requested'.

8. View member_directory_v
   id, full_name, profession, organization, designation, city, division,
   category_name, photo_storage_key - members with status active and
   directory_visible only. No member_no, verify_code, email, phone, bio,
   user_id.

9. View member_verification_v  (QR check, one row per ID card)
   verify_code, member_no, full_name, category_name, status (member status),
   valid_until (member), is_valid = card active AND member active AND
   (valid_until IS NULL OR valid_until >= today in Asia/Dhaka).
   No email, phone, user_id.

Grants: default privileges give dcenter_app SELECT, INSERT, UPDATE on the new
tables and SELECT, INSERT, UPDATE on the views (views over several tables are
not updatable, so writes fail). No DELETE. EXECUTE on next_number.

Edge cases
- Life member: valid_until NULL, period_end NULL, is_valid true.
- valid_until yesterday: is_valid false even if status is still active.
- Suspended or hidden member: not in the directory; QR check still answers
  (suspended: is_valid false). Replaced/revoked card: is_valid false.
- Upgrade to the same category, or a second open request: rejected.
- Category fee lowered to 0: allowed; existing applications keep their fee.

Tests (db/tests/03b_membership_ext; every write inside BEGIN ... ROLLBACK)
- t01 (app) the three new tables and two views have exactly the Contract
            columns; the new columns exist on categories, applications,
            members.
- t02 (app) the four categories have the benefits, voting and committee
            values above.
- t03 (app) next_number('application:2099') 1, 2; a call in a rolled-back
            savepoint uses no number (next is 3); scope 'member:2099' and
            'bad' rejected.
- t04 (app) a new application gets APP-<year>-NNNNN and the category fee;
            changing the category fee leaves it unchanged.
- t05 (app) application CHECKs reject: status changes_requested, division
            comilla, experience_years 80, eligibility_result without time,
            eligibility_failed with eligible, correction_requested without
            correction_note; document status replaced is accepted.
- t06 (app) periods: end before start, NULL end on annual category, end on
            one_time category, bad source, duplicate start all rejected; life
            period with NULL end accepted.
- t07 (app) change requests: same category rejected; second open request
            rejected; approved without decider rejected.
- t08 (app) directory view shows an active visible member and hides a
            suspended one and a hidden one; has no member_no, verify_code,
            email, phone, bio, user_id column.
- t09 (app) verification view: life member true, valid_until yesterday false,
            suspended false, replaced card false.
- t10 (app) insufficient_privilege on DELETE/TRUNCATE of the three new tables;
            writing through either view fails.
- t11 (app) updated_at changes on UPDATE of the three new tables.
- t12 (app) with enable_seqscan off: members count by status and category,
            members by division, periods by member, open request by member,
            sequence by scope each use an index.
Regression: 00_common, 01_foundation, 02_users_auth_audit, 03_membership.

Acceptance criteria
- Staging: dry run shows only 0006 pending; 0006 applies; all five test
  folders pass; 4 categories, 0 applications, 0 members afterwards.
- Commit, then live: 0006 applies; ledger has 6 rows; categories show the
  new values.
