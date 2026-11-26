# DB-09 Staging sample data and speed check

Host adaptations (added 2026-11-26; these override the text below)
- Database names: dcab_staging = dcenter_staging; dcab_prod / live =
  dcenter_dcab. The loader refuses (exit 2) unless the configured staging
  database AND current_database() are exactly dcenter_staging and the live
  database is a different name. There is no DCAB_EXPECTED_DB variable here.
- This host has no SSH or remote psql: db/seed/load_sample.sh calls
  tools/remote_db.py seed-sample, which uploads db/ and runs
  db/server/dbtool.py seed-sample on the server as dcenter_migrator, like
  migrate.sh. That command is the one script change in this step
  (db/server/dbtool.py); migrate, test and sql are unchanged.
- The loader records each loaded file in dcab_meta.sample_loads (created by
  the loader in the tool's own schema, never on live). Exit 3 when every
  sample file is already loaded (nothing added). If a file fails (or the
  cPanel runner stops), that file rolls back alone and the next run continues
  with the remaining files - no delete is ever needed. Exit 3 also when any
  migration is pending, and when sample users exist without a recorded load.
- Step 8 had not been supplied; DB-08 (0013) was written from the step 7 and
  9 guides and provides notifications, outbound_messages, contact_messages,
  receipts, leadership_v, member_payments_v and finance_daily_v. DB-05 here
  has refunds (approved, append-only) instead of "reversals": the 20
  reversals are full refunds. Payments are inserted directly as posted
  (the payments_post trigger checks the amount and marks the invoice paid).
- Events are inserted with temporary future dates, registered while open (the
  registration triggers refuse closed events), then moved to their real dates
  with UPDATE ... WHERE slug LIKE 'sample-event-%'. That and linking members
  to their applications (UPDATE ... WHERE) are the only UPDATEs; there is no
  DELETE, TRUNCATE, DROP or disabled trigger.
- Member numbers come from dcab.next_member_no(join year); application,
  invoice, receipt and certificate numbers from their column defaults, so
  later real records in staging continue the same counters.
- Committees: the central committee has every position including Executive
  Member (4) - 23 people; no committee rule allows only one per division here.
- Codes: member ID-card verify codes are SAMPLE + 16 digits (the DB-03 code
  rule allows digits); ticket and certificate codes start with SAMPLE/SAMPL.
- Test independence: only two earlier tests needed changes (see list).
  The DB-05 t02 money test still checks every *_poisha column is bigint.
- Folder names here: 00_common, 01_foundation, 02_users_auth_audit,
  03_membership, 03b_membership_ext, 04_committees_leadership, 05_finance,
  06_events_training, 07_website_cms, 08_notifications_contact_settings,
  09_scale. Migrations 0001-0013 applied, none pending.
- Speed checks keep the best of three runs of EXPLAIN (ANALYZE, BUFFERS) to
  avoid one-off cache misses, and print each time next to its limit in the
  OK line.

Test files changed for independence
- db/tests/04_committees_leadership/t03_one_central.sql: first sets any
  active central committee inactive inside its transaction (ROLLBACK restores
  it), then checks the same rule: a second active central committee fails, an
  inactive one is allowed.
- db/tests/07_website_cms/t07_hero_slides.sql: reads only its own slides
  (media keys c07/...) from hero_slide_public_v; still checks that inactive
  and expired slides are hidden and the order is by display_order.

Purpose
Fill dcab_staging with realistic made-up data at the size DCAB must handle,
prove the busiest queries stay fast at that size, and make every earlier
test pass whether or not other data is present, so the backend and frontend
phases can be built and checked against a full database.

Scope
Exactly these files, nothing else:
- db/seed/sample/01_users_members.sql ... 09_notifications_contact.sql  nine
  sample data files (section Sample data).
- db/seed/load_sample.sh                 loads the sample files.
- db/tests/09_scale/t01..t08.sql         eight speed and sanity checks.
- Changes to earlier test files in db/tests/02_ to 08_ only where a test
  assumes the database is otherwise empty (section Test independence).
No new migration. No change to any migration, reference seed, migrate.sh,
load_reference.sh, run_tests.sh or spec. No delete or cleanup script.

Sample data (all made up; generated with generate_series and fixed random
seeds via setseed so every load gives the same data)
Every sample row is recognisable:
- user emails: sample.<n>@example.test; phones +88017000NNNNN.
- names: built from short lists of common Bangladeshi first and last names,
  never a real public person.
- slugs, storage keys, codes: start with sample- (keys) or contain SAMPLE
  where a format allows letters.
- password_hash: one fixed argon2id hash of a long random string that nobody
  knows, so no sample account can sign in until the backend sets a password.
Files and counts:
01_users_members      10,000 member users plus 5 staff users (one per staff
                      role plus a second admin). 10,000 members: life 1,200,
                      professional 4,300, general 3,500, student 1,000;
                      spread over the 8 divisions; about 5% expired, 1%
                      suspended, 3% hidden from the directory.
02_applications       10,000 approved applications (one per member) plus
                      300 open ones in every open status; 25,000 documents.
03_periods_finance    membership periods for each member's history (life:
                      one, others: 1 to 3 years); one invoice, one posted
                      payment and one receipt per paid period and
                      application, mixed methods; 40 manual payments pending
                      verification; 20 reversals.
04_committees         the active central committee with one person in each
                      of the nine positions (two Directors, three Advisers,
                      eight Founding Members), 3 sub-committees and the 8
                      divisional committees with conveners and members; one
                      dissolved older central committee as history.
05_events_training    120 events over two years (past and upcoming, some
                      members-only, some paid, some full); 25,000
                      registrations; attendance for past events; 30
                      courses; 3,000 enrolments; certificates for completed
                      courses and for each member's latest period.
06_cms                300 media rows (sample- keys, no real files), 4 hero
                      slides, 400 posts of every kind (8 in Latest updates,
                      3 pinned notices, 5 scheduled in the future), 60
                      gallery items, 12 publications (some members-only), 12
                      partners. The About page and partner organizations from
                      the reference seed are not touched.
07_notifications      100,000 notifications (30% unread), 50,000 outbound
                      messages in every status.
08_contact            2,000 contact messages in every status.
09_finish             ANALYZE of every table in schema dcab.

db/seed/load_sample.sh
- Same env loading and no-print rules as migrate.sh; connects as
  dcab_migrator.
- Refuses with exit 2 unless current_database() is exactly dcab_staging
  (not just "not prod") and DCAB_EXPECTED_DB is exactly dcab_staging.
- Refuses with exit 3 if sample data is already present (a user with an
  @example.test email exists), so it is never loaded twice.
- Refuses with exit 3 if any migration file is pending (it runs
  migrate.sh --dry-run first).
- Runs the nine files in order, each in one transaction, stops at the first
  error, prints one line per file with its row counts and time taken.
- Uses only INSERT. Contains no DELETE, UPDATE without WHERE, TRUNCATE or
  DROP.

Test independence
Earlier tests were written for an empty database. With sample data present,
some would fail for the wrong reason. Change only those test files so that:
- each test checks only rows it created itself (filter by the ids it
  inserted), and
- when a rule allows only one active row (one active central committee, one
  active committee per division), the test first sets the existing sample
  row aside inside its own transaction (for example dissolve it), then runs
  its check; the ROLLBACK at the end puts everything back.
- the meaning of each test does not change: same rule checked, same
  expected result. List every test file changed and why.

Functional rules
- Sample data is loaded only into dcab_staging, only once, and only by
  load_sample.sh.
- Sample data obeys every constraint and trigger; nothing is disabled while
  loading.
- No sample row can be mistaken for a real person or used to sign in.
- dcab_prod never receives sample data: the loader cannot run there, and the
  release process (backend phase) only applies migrations and reference
  seed.

Edge cases
- Loader run a second time: exit 3, nothing added.
- Loader run while 0009 or later is pending: exit 3, nothing added.
- A sample file fails in the middle: that file rolls back, the loader stops,
  earlier files stay; the message names the file. Fixing it needs my yes and
  a fresh staging copy, because there is no delete script (ask me).
- Sample capacity-limited events: some are exactly full, so the backend
  "event is full" path can be tried.

Non-functional rules
- Loading all nine files takes under 5 minutes on the server.
- The loader takes a backup first, like migrate.sh, into DCAB_BACKUP_DIR.
- Plain ASCII, LF line endings, no byte-order mark. load_sample.sh is
  executable.

Tests (db/tests/09_scale) - run after loading; each uses EXPLAIN (ANALYZE,
BUFFERS) and fails if the execution time is over the limit, printing the
time either way.
- t01 (app)  counts: 10,000 members in the four categories as listed;
             member_directory_v has between 9,000 and 9,700 rows.
- t02 (app)  directory search full_name ILIKE '%rahman%' OR profession ILIKE
             '%engineer%' ... LIMIT 50: under 50 ms.
- t03 (app)  admin application queue (status submitted or under_review,
             ordered by submitted_at, LIMIT 50): under 20 ms.
- t04 (app)  members count by status and category (statistics bar): under
             50 ms.
- t05 (app)  leadership_v: exactly the central committee people, in position
             order; under 20 ms.
- t06 (app)  member_payments_v for one member, and finance_daily_v for the
             last 30 days: each under 50 ms.
- t07 (app)  home page set: hero_slide_public_v, latest_updates_v LIMIT 4,
             upcoming published events LIMIT 3, notices LIMIT 5: each under
             20 ms.
- t08 (app)  a member's newest 20 notifications, unread count, and
             member_verification_v by verify_code: each under 10 ms.
Regression: every earlier test folder passes with the sample data present.

Acceptance criteria
- bash db/migrate.sh --dry-run shows 0001 to 0008 applied and nothing
  pending.
- bash db/seed/load_sample.sh loads all nine files, prints counts and times,
  and finishes in under 5 minutes. A second run exits 3 and adds nothing.
- All test folders pass, 00_common to 09_scale, with sample data present.
- git diff shows no change to any migration, reference seed, script or spec;
  only the new sample files, the loader, 09_scale tests and the listed test
  files changed.

Assumptions
- DB-01 to DB-08 are applied and committed.
- The server is a normal VPS (2+ CPU, 4+ GB RAM). If a speed limit fails
  only because the server is small, report the time and ask me before
  changing any limit or adding any index (a new index needs a new migration
  and its own spec).
- dcab_staging keeps the sample data for the backend and frontend phases.
