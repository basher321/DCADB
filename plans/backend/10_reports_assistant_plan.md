# Plan: BE-10 Admin dashboard, reports and the assistant chat
(specs/backend/10_reports_assistant.md)

Written 2026-11-27 from CLAUDE.md, every spec in specs/db (01-13) and
specs/backend (02-09), and the BE-10 spec last.

## 0. Decisions and host adaptations
- Host mapping (CLAUDE.md "Backend host adaptations"): backend/ -> api/;
  routes /api/v1/... -> /v1/...; pytest runs on the server against
  dcenter_staging with `python tools/test_api.py` (each test rolled back);
  there is no dev server, uvicorn port or run_dev.sh (see section 5).
- DB-13 (specs/db/13_assistant.md, migration 0017, committed and applied to
  staging and live on 2026-11-27 with the owner's "do all"): creates
  assistant_answers and assistant_unanswered, which BE-10 needs but no
  earlier step made. BE-10 itself makes no database change.
- Table/column names from the earlier steps (the spec's words -> the schema):
  - "reversed"/"reversals" -> dcab.refunds (approved_at, amount_poisha,
    payment_id); payments have no reversed status (BE-06 plan section 0).
  - "archived" members -> members.terminated_at (status terminated).
  - "display_order" -> assistant_answers.display_order; the API field is
    `order` as the spec names it.
  - "events held" -> events with status published or completed whose
    ends_at is in the range and already past (cancelled/draft not counted).
  - "confirmed and pending registrations" -> event_registrations.status in
    ('confirmed', 'pending_payment').
  - application stages: draft, submitted, correction_requested,
    eligibility_failed, payment_pending, under_review, approved, rejected,
    withdrawn (DB-03b).
- Topic labels for suggestions are assistant_answers.topic (DB-13 keeps it
  2..60 characters and unique in any case).
- Keywords are single words (letters and digits, no spaces), because
  matching is word by word; the API stores them lower-case in Unicode NFC.
- Dhaka day boundaries: a date d in Asia/Dhaka covers
  [d 00:00 +06, d+1 00:00 +06). Payments use the indexed expression
  `(posted_at AT TIME ZONE 'Asia/Dhaka')::date` (payments_posted_day_idx),
  the same one finance_daily_v groups by.
- Money: integer poisha in JSON (`*_poisha`) with `*_display` text built by
  a signed variant of core/money.format_taka ("-৳500" for a negative net).
  CSV money is taka with two decimals ("-500.00" when negative).
- Range check: from > to, or to - from > 3 years (to > from + 3 calendar
  years, so exactly 3 years passes and 3 years + 1 day fails) -> 422
  bad_date_range.
- Cache: core/cache.py, a dict guarded by a lock, (key -> (expires_at,
  value)), monotonic clock, `get_or_set(key, ttl, fn)` and `clear()`. One
  process (Passenger may run more; each keeps its own copy, which is fine
  for 60 s / 5 min data). The dashboard key is ("dashboard", role); report
  keys are ("report", name, role, filters). CSV exports reuse the cached
  data but always write their audit row. Tests clear the cache in an
  autouse fixture inside each BE-10 test file.
- Audit for the unanswered "reviewed" mark: CLAUDE.md says every staff
  change writes an audit row, so it writes assistant.question_reviewed
  (the spec lists only assistant.answer_changed).

## 1. Files (all under api/; nothing else changes)
- app/core/cache.py - TTL cache described above.
- app/services/dashboard_service.py - `build(db, role) -> dict` with the
  five section builders; `SECTIONS_BY_ROLE`; cached 60 s per role.
- app/services/report_service.py - `check_range`, `months(from, to)`,
  `membership_growth`, `applications`, `revenue(group)`,
  `members_by_division`, `engagement`, `to_csv(name, data)`; cached 5 min
  per role and filter; `signed_display(poisha)`.
- app/services/assistant_service.py - `normalise`, `words`, `score`,
  `choose(db, question)`, `answer(db, question)` (live sources,
  fallback, unanswered row), admin CRUD (`list_answers`, `create`,
  `update`, `list_unanswered`, `mark_reviewed`), `test(db, question)`.
- app/api/admin_dashboard.py - GET /v1/admin/dashboard
  (require_roles("admin", "finance", "content_editor"); super_admin passes).
- app/api/admin_reports.py - GET /v1/admin/reports/<name> and
  /v1/admin/reports/<name>.csv for the five reports, roles as the spec.
- app/api/assistant.py - POST /v1/assistant/ask (public, 20/min/IP).
- app/api/admin_assistant.py - /v1/admin/assistant/answers (GET, POST,
  PATCH /{id}), /unanswered (GET), /unanswered/{id}/reviewed (POST),
  /test (POST); require_roles("admin", "content_editor").
- app/schemas/reports.py - response models (extra forbidden) for the
  dashboard and each report; Literal for group (month|day).
- app/schemas/assistant.py - AskIn {question 1..500}, AskOut {answer,
  topic, suggestions}, AnswerIn/AnswerPatch/AnswerOut (topic, keywords,
  answer, answer_source Literal['static','membership_fees',
  'upcoming_events'], order, is_active), UnansweredOut/Page, TestOut.
- app/main.py - include the four routers (wiring only).
- tests/test_dashboard.py, tests/test_reports.py, tests/test_assistant.py.

## 2. SQL per section and report (:a/:b are Dhaka dates; :lo/:hi the
## matching timestamptz bounds; every value is a bound parameter)

Dashboard
- members:
  `SELECT c.code, c.name, count(m.id) FROM membership_categories c LEFT JOIN
  members m ON m.category_id = c.id AND m.status = 'active' GROUP BY c.id`
  -> members_status_category_idx (status, category_id).
  Pending: `SELECT status, count(*) FROM membership_applications WHERE status
  IN ('submitted','payment_pending','under_review') GROUP BY status`
  -> membership_applications_status_submitted_at_idx.
  Expiring: `SELECT count(*) FROM members WHERE status = 'active' AND
  valid_until BETWEEN :today AND :today + 30` -> members_valid_until_idx.
- money: this month and the last 8 months, one query each:
  received `SELECT (posted_at AT TIME ZONE 'Asia/Dhaka')::date, ... FROM
  payments WHERE status = 'posted' AND (posted_at AT TIME ZONE
  'Asia/Dhaka')::date BETWEEN :a AND :b` grouped by month ->
  payments_posted_day_idx; reversed `SELECT ... FROM refunds WHERE
  approved_at >= :lo AND approved_at < :hi` (20 rows; no index on
  approved_at - small table, sequential); pending verification (same rule
  as BE-06 summary: status pending and manual, or held for review) ->
  payments_status_created_at_idx; open invoices -> invoices_status_due_on_idx.
- events: sign-ups `SELECT count(*) FROM event_registrations WHERE status
  IN ('confirmed','pending_payment') AND created_at >= :lo AND created_at <
  :hi` (no created_at index on event_registrations; 25,040 rows,
  sequential, measured in block 6). Next 3: `SELECT id, slug, title,
  starts_at, city, mode, seats_left FROM event_public_v WHERE status =
  'published' AND starts_at > now() ORDER BY starts_at LIMIT 3` ->
  events_status_starts_at_idx; seats_left per event ->
  event_registrations_event_status_idx.
- activity: `AUDIT_SELECT ORDER BY a.occurred_at DESC, a.id DESC LIMIT 5`
  -> audit_logs_occurred_at_idx; items via schemas.audit.audit_item.
- inbox: `SELECT count(*) FROM contact_messages WHERE status = 'new'` and
  the newest 5 (id, name, subject, created_at) -> contact_messages_inbox_idx.

Reports
a. membership-growth (per Dhaka month from generate_series(month of :a,
   month of :b, '1 month'), LEFT JOINed so empty months are zeros):
   - new by category: `SELECT date_trunc('month', joined_on), c.code,
     count(*) FROM members m JOIN membership_categories c ... WHERE
     joined_on BETWEEN :a AND :b GROUP BY 1, 2` (no joined_on index;
     9,985 rows, sequential).
   - renewals: `membership_periods WHERE source = 'renewal' AND status =
     'active' AND period_start BETWEEN :a AND :b`; upgrades: `source =
     'upgrade' AND period_start ...` (18,835 rows, sequential; the indexes
     are member_id/category_id).
   - expiries: `members WHERE valid_until BETWEEN :a AND least(:b,
     :today - 1)` -> members_valid_until_idx. A member who renewed has a
     later valid_until, so one whose valid_until is in the month did not
     renew.
   - active_at_month_end (estimate): for each month end e, `count(*) FILTER
     (WHERE joined_on <= e AND (terminated_at IS NULL OR terminated_at >=
     e + 1 at 00:00 Dhaka) AND (valid_until IS NULL OR valid_until >= e))`
     in one pass over members joined to the month list (36 months max).
   - Answer: months[] {month, new_members {code: n}, new_total, renewals,
     upgrades, expiries, active_at_month_end, active_at_month_end_is_estimate:
     true}, plus "estimate_note".
b. applications: `SELECT status, count(*) FROM membership_applications WHERE
   created_at >= :lo AND created_at < :hi GROUP BY status` (no created_at
   index; 10,300 rows, sequential); approved:
   `SELECT count(*), avg(days), percentile_cont(0.5) WITHIN GROUP (ORDER BY
   days) FROM (SELECT extract(epoch FROM reviewed_at - submitted_at)/86400
   AS days ... WHERE status = 'approved' AND <same range> AND submitted_at
   IS NOT NULL AND reviewed_at IS NOT NULL)`; rejected count. All nine
   statuses are listed, zero when absent. Days rounded to 0.1.
c. revenue (group month|day; buckets from generate_series so gaps are
   zeros):
   received: `SELECT (p.posted_at AT TIME ZONE 'Asia/Dhaka')::date AS day,
   p.method, i.purpose, sum(p.amount_poisha) FROM payments p JOIN invoices i
   ON i.id = p.invoice_id WHERE p.status = 'posted' AND (p.posted_at AT TIME
   ZONE 'Asia/Dhaka')::date BETWEEN :a AND :b GROUP BY 1, 2, 3` ->
   payments_posted_day_idx, invoices pkey.
   reversed: `SELECT (f.approved_at AT TIME ZONE 'Asia/Dhaka')::date, p.method,
   i.purpose, sum(f.amount_poisha) FROM refunds f JOIN payments p ... JOIN
   invoices i ... WHERE f.approved_at >= :lo AND f.approved_at < :hi GROUP
   BY 1, 2, 3` (refunds 20 rows; pkeys for the joins). A reversal is
   counted under the original payment's method and invoice purpose, so
   every split adds up to the totals.
   Answer: totals {received, reversed, net}, rows per bucket, by_purpose
   (all 8 purposes), by_method (all 6 methods), each with *_poisha and
   *_display.
d. members-by-division: `SELECT COALESCE(m.division, 'Not set'), c.code,
   count(*) FROM members m JOIN membership_categories c ON c.id =
   m.category_id WHERE m.status = 'active' GROUP BY 1, 2` ->
   members_status_category_idx (or members_status_idx). The eight
   divisions are always listed, "Not set" last.
e. engagement (all for the range):
   - events held: `events WHERE status IN ('published','completed') AND
     ends_at >= :lo AND ends_at < :hi AND ends_at < now()` (120 rows).
   - registrations confirmed and attended for events that ended in the
     range: `event_registrations r JOIN held e` -> event_registrations
     _event_status_idx; attended via `event_attendance` joined on
     registration_id (its unique constraint index); rate = attended /
     confirmed (null when 0 confirmed), 2 decimals.
   - training enrolments `enrolled_at` in range, completions and CPD points
     `completed_at` in range, status completed (training_enrolments 3,000
     rows, sequential).
   - certificates by kind: `issued_on BETWEEN :a AND :b GROUP BY kind`
     (10,720 rows, sequential), all three kinds listed.
   - contact messages by status: `created_at` in range (2,000 rows;
     contact_messages_inbox_idx covers status, created_at).
   - notifications sent and read: `SELECT count(*), count(read_at) FROM
     notifications WHERE created_at >= :lo AND created_at < :hi` (100,058
     rows; no created_at-first index, so sequential - the largest scan in
     this step; measured in block 6 against the 1 s limit).

Queries without a fitting index are listed honestly above; the spec allows
no database change, so block 6 measures them and stops if any is over its
limit (open question 1).

## 3. Keeping money equal to finance_daily_v
- Received uses exactly the view's rule: payments with status posted,
  grouped by `(posted_at AT TIME ZONE 'Asia/Dhaka')::date` and method, the
  range filtered on that same expression. So for any range,
  sum(received by method) = `SELECT method, sum(amount_poisha) FROM
  finance_daily_v WHERE day BETWEEN :a AND :b GROUP BY method`.
- The view has no refunds; reversed comes from refunds by Dhaka day of
  approved_at, exactly as the BE-06 finance summary and payments CSV do;
  net = received - reversed.
- The dashboard's money section calls the same report functions for this
  month and the last 8 months, so dashboard, revenue report and the BE-06
  summary agree.
- A test sums finance_daily_v for a 2031 range and compares it with the
  report's received totals (total and per method).

## 4. Assistant matching
Steps (assistant_service.choose):
1. q = NFC(question).lower(); words = re.findall(r"[\wঀ-৿]+", q)
   (the Bengali block is added because vowel signs are combining marks that
   \w alone would split on).
2. Load active answers ordered by display_order, id (5 rows; index
   assistant_answers_active_order_idx).
3. For each answer: score = number of its keywords k for which some word
   w satisfies w.startswith(k).
4. Best = highest score; ties -> lower display_order (first in the list).
   Score 0 -> fallback.
5. Build the answer text: static -> answer; membership_fees -> live
   categories (is_active, ORDER BY fee_poisha, sort_order): first "Name is
   ৳N per year", then "Name ৳N per year", one_time ones "(one time)",
   joined with ", " and " and " before the last, ending with ".";
   upcoming_events -> next 3 from event_public_v (published, starts_at >
   now()) as "Title on 12 Dec in Dhaka" (Dhaka date; "online" when there
   is no city), joined with "; " and ending with "."; none -> "There are no
   upcoming events right now."
6. Suggestions: topics of the other active answers in display_order, up to 4.
7. Fallback: fixed text, INSERT INTO assistant_unanswered (question) only,
   topic null, suggestions = first 4 topics. Log line {"assistant":
   "<topic or fallback>"} - never the question.

Worked examples (starting answers from DB-13)
- English "What are the fees?" -> words [what, are, the, fees]; Membership
  fees: "fee" and "fees" both prefix "fees" -> 2; Renewal 0; Digital ID 0
  ("id" is not a prefix of any word); Events 0; Applications 0. Winner
  Membership fees -> "Student is ৳500 per year, General / Associate ৳1,000
  per year, Professional ৳2,000 per year and Life member ৳25,000 (one
  time)." Suggestions: Renewal, Digital ID, Events, Applications.
- Bangla "ফি কত" -> NFC, words [ফি, কত]; Membership fees keyword "ফি"
  prefixes "ফি" -> 1; all others 0 -> the same live fee answer.
- Fallback "hello" -> words [hello]; no keyword is a prefix -> score 0 ->
  "I can help with fees, renewal, your digital ID, events and
  applications. Which one do you need?"; one assistant_unanswered row with
  question "hello"; topic null.

## 5. Commands later (host versions of blocks 5 and 6)
1. `python tools/deploy_api.py` - uploads api/ to ~/dcab_api and restarts
   the one Python app at api.dcaban.org (live database dcenter_dcab; the
   new routes go live; no package or env change).
2. `python tools/remote_db.py sql staging "<count query>"` - read-only, as
   dcenter_app on dcenter_staging: counts of assistant_answers,
   assistant_unanswered, audit_logs (before and after).
3. `python tools/test_api.py -x` - pytest on the server against
   dcenter_staging, every test rolled back; stops at the first failure.
4. Block 6: `python tools/remote_db.py sql staging "EXPLAIN (ANALYZE,
   BUFFERS) <query>"` for each report query (last 12 months) and the
   dashboard queries - read-only transaction, staging, dcenter_app.
5. Block 6 curl: there is no local dev server or port 8100 on this host;
   the deployed app is the server. `curl -s -X POST
   https://api.dcaban.org/v1/assistant/ask -H "Content-Type:
   application/json" -d '{"question":"what are the fees"}'` - answers from
   the live database; a fees question writes nothing (only fallbacks
   write). Nothing to start or stop.
6. After the owner's review: git commit (no push).

## 6. Coverage
Dashboard sections and rules
- Sections by role -> section 1 SECTIONS_BY_ROLE; absent, not empty ->
  build() adds only allowed keys; 60 s per role -> cache key ("dashboard", role).
Reports a-e -> section 2 a-e; CSV + audit report.exported -> admin_reports
  .csv routes; 5 min cache -> section 0.
Assistant -> section 4; rate limit -> ratelimit.hit("assistant", ip, 20,
  60); admin endpoints -> section 1 admin_assistant.py.
Functional rules
- Read-only except assistant tables and audit -> only assistant_service
  and the CSV/admin routes write (assistant_answers, assistant_unanswered,
  audit_logs); a test compares counts.
- Roles -> require_roles per route + SECTIONS_BY_ROLE; finance has no
  engagement, editors no money (tests).
- Money equal to finance_daily_v -> section 3 + test.
- Live fees and events -> section 4 step 5 (no stored numbers).
- No personal data -> DB-13 has no asker columns; log only the topic.
- Every CSV export audited -> report.exported in the same transaction.
Edge cases
- 3 years + 1 day -> 422 bad_date_range (check_range; test).
- Empty month zeros -> generate_series buckets (test).
- Inactive category leaves the fee answer -> is_active filter (test).
- "ফি কত" -> section 4 example (test).
- "hello" -> fallback + one row (test).
- 501 characters -> AskIn max_length 500 -> 422 (test).
- Unlisted role -> 403 (tests for finance on engagement, editor on
  revenue, member on dashboard).
Tests -> tests/test_dashboard.py (five sections, finance, editor, member
  403, revenue this month = posted - reversed for test payments in a far
  test month via the service with a fixed "today"), test_reports.py
  (growth in 2031 months, empty month, estimate flag, applications counts
  and average days, revenue by purpose/method and = finance_daily_v,
  group=day, division "Not set", engagement 0.75, CSV header + audit,
  finance revenue CSV ok / engagement 403, range 422), test_assistant.py
  (live fee answer changes with a test fee change, renewal, Bangla,
  hello + one row with only the question, 21st 429, admin test stores
  nothing, editing writes audit, 501 -> 422, inactive category).
  Test data uses 2031 (or 2001 for ended events) and test-made rows, so
  staging sample data cannot change the expected numbers.
Acceptance
- pytest all pass, counts unchanged -> commands 2-3.
- Dashboard as super admin returns all sections -> test_dashboard; fees
  answer has the four fees -> block 6 curl.
Non-functional
- Timings -> block 6 EXPLAIN ANALYZE; assistant under 50 ms (5 answers +
  4 categories or 3 events). UTF-8, LF, no BOM for every file.

## 7. Open questions
1. "Each query uses indexes": some report queries filter columns that have
   no index (members.joined_on, membership_periods.period_start,
   membership_applications.created_at, event_registrations.created_at,
   training_enrolments dates, certificates.issued_on, refunds.approved_at,
   notifications.created_at). The spec forbids a database change, so they
   are sequential scans over at most 100,058 rows. Block 6 measures them;
   if any is over its limit it stops and asks. Indexes could be a small
   later DB step if wanted.
2. The dashboard money test needs "this month": test payments posted now
   would mix with sample data, so the test calls the service with a fixed
   far-future "today" (2031-06-15) and checks posted - reversed for test
   payments in that month; the route test checks shape and roles.

## 8. Review (2026-11-27, block 3)
Coverage: every dashboard section, report a-e, assistant rule, edge case,
test and acceptance criterion maps to sections 2, 4 and 6 (table in the
review report). Gaps found and fixed in this plan:
- Testability of "this month": dashboard_service.build(db, role, today=None)
  and report functions take an optional `today`, so tests can use a fixed
  2031 date; the route always uses dhaka_today().
- members-by-division with sample data: the test reads the report, adds a
  test member with no division, clears the cache, reads again and expects
  "Not set" (for that category) to grow by exactly 1.
- Engagement 0.75: the test makes a future public event (the DB-06
  registration triggers refuse past events), adds 4 confirmed guest
  registrations and 3 check-ins, then moves the event to March 2001 and
  asks for 2001 only.
Checks:
- Writes: assistant_unanswered (fallback), assistant_answers (admin
  create/edit), assistant_unanswered.reviewed_at/by (admin), audit_logs
  (report.exported, assistant.answer_changed, assistant.question_reviewed).
  Nothing else; reports and dashboard only SELECT.
- Roles: route dependencies match the spec; super_admin passes every
  require_roles (BE-03 rule) and is listed for the dashboard anyway;
  finance never gets events/activity/inbox or engagement; editors never get
  money or revenue.
- Money: received uses the finance_daily_v rule and the same Dhaka-day
  expression; reversed is refunds by Dhaka day; no other source.
- Personal data: the request log has method, path, status and time only
  (no IP, no body); the assistant logs only the topic or "fallback";
  assistant_unanswered has no asker column.
- Sequential scans: listed in section 2 and open question 1 (largest:
  notifications 100,058 rows for engagement).
- Sample data: every expected number comes from rows the test makes in
  2031 / 2001 or from a before/after difference.
- Outside Scope: DB-13 (its own step, done); nothing else.
