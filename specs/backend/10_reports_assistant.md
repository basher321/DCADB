# BE-10 Admin dashboard, reports and the assistant chat

Purpose
Give staff the numbers they need (the admin dashboard and five reports with
CSV export) and give visitors the keyword-based assistant chat with live fee
and event answers, using tables and views from all earlier database steps.
Read-only except for the assistant's own tables and audit rows.

Scope
Exactly these files and changes, nothing else:
- backend/app/services/dashboard_service.py, report_service.py,
  assistant_service.py
- backend/app/core/cache.py      tiny in-memory TTL cache (one process).
- backend/app/api/admin_dashboard.py, admin_reports.py, assistant.py,
  admin_assistant.py
- backend/app/schemas/reports.py, assistant.py
- backend/tests/test_dashboard.py, test_reports.py, test_assistant.py
- main.py wiring only.
No new packages. No database change. No AI model or outside service. No
frontend.

Contract
Dates: from and to are dates in Asia/Dhaka, to inclusive, at most 3 years
apart (422 bad_date_range otherwise); months are Dhaka calendar months.
Money in poisha with a matching *_display text.

1. Dashboard
   GET /api/v1/admin/dashboard (any staff role). Sections by role:
   - members (admin, super_admin, content_editor, finance): active members,
     by category, pending applications (submitted, payment_pending,
     under_review), members expiring in 30 days.
   - money (admin, super_admin, finance): revenue this month (net), last 8
     months net for the chart, payments pending verification, open invoices.
   - events (admin, super_admin, content_editor): event sign-ups this month
     (confirmed and pending registrations created this month), next 3
     events with seats left.
   - activity (admin, super_admin): newest 5 audit rows (same shape as
     BE-03).
   - inbox (admin, super_admin, content_editor): new contact messages.
   A section the role may not see is absent from the answer, not empty.
   Cached 60 seconds per role.
2. Reports (GET, require_roles as noted; each also has a .csv version with
   the same filters that writes audit report.exported with the report name
   and range; CSV is UTF-8 with a header row, money as taka with two
   decimals)
   a. /api/v1/admin/reports/membership-growth?from&to (admin) - per month:
      new_members by category (joined_on in month), renewals (periods
      with source renewal and status active whose period_start is in the
      month), upgrades (periods with source upgrade in the month), expiries (members whose valid_until fell in
      the month and who did not renew), active_at_month_end. The last is
      an estimate because past status changes are not stored: members with
      joined_on <= month end, not archived before month end, and
      valid_until NULL or >= month end. The answer says "estimate" next to
      it.
   b. /api/v1/admin/reports/applications?from&to (admin) - count by status
      for applications created in range; approved count; average and median
      days from submitted_at to reviewed_at for approved ones; rejection
      count.
   c. /api/v1/admin/reports/revenue?from&to&group=month|day (admin,
      finance) - received, reversed, net; split by invoice purpose and by
      payment method; from posted payments and reversals (posted_at and
      reversed_at in range), consistent with finance_daily_v.
   d. /api/v1/admin/reports/members-by-division (admin) - current active
      members per division and category (unknown division as "Not set").
   e. /api/v1/admin/reports/engagement?from&to (admin, content_editor) -
      events held, registrations (confirmed), attendance count and rate
      (attended / confirmed for events that ended), training enrolments,
      completions, CPD points awarded, certificates issued by kind, contact
      messages by status, notifications sent and read rate.
   Each report is cached 5 minutes per role and filter. Each query uses
   indexes (checked in tests with the sample-data plans in block 6).
3. Assistant (public)
   POST /api/v1/assistant/ask {question 1..500 characters}
   - Rate limit 20 per minute per IP (429).
   - Matching: lower-case the question, split into words (keeping Bangla
     letters), and for each active assistant_answers row count how many of
     its keywords appear in the question (a keyword matches a word that
     starts with it, so "renew" matches "renewal"). Highest count wins; a
     tie goes to the lower display_order. Zero matches -> fallback.
   - answer_source static: the stored answer.
     membership_fees: built live from active membership_categories, for
     example "Student is ৳500 per year, General / Associate ৳1,000 per
     year, Professional ৳2,000 per year and Life member ৳25,000 (one
     time)."
     upcoming_events: the next up to 3 published upcoming events, for
     example "Annual general meeting on 12 Dec in Dhaka; ...", or "There are
     no upcoming events right now." when none.
   - Fallback answer: "I can help with fees, renewal, your digital ID,
     events and applications. Which one do you need?" and the question is
     stored in assistant_unanswered (only the question text; no user, IP or
     time zone; created_at only).
   - Answer: {answer, topic or null, suggestions: up to 4 topic labels}.
   - Questions are never logged in full (log only the topic or "fallback").
4. Assistant admin (require_roles("admin", "content_editor"))
   GET/POST/PATCH /api/v1/admin/assistant/answers - topic, keywords (1..30,
     each 2..40 characters, lower-case), answer, answer_source, order,
     is_active. Audit assistant.answer_changed.
   GET  /api/v1/admin/assistant/unanswered?reviewed=false&page= ;
   POST /api/v1/admin/assistant/unanswered/{id}/reviewed.
   POST /api/v1/admin/assistant/test {question} - shows which answer would
     be chosen and its score, without storing anything.

Functional rules
- Reports and the dashboard only read data; the only writes in this step
  are assistant tables and audit rows.
- Each staff role sees only the dashboard sections and reports listed for
  it; finance never sees engagement-only data it does not need, and
  content editors never see money.
- Money totals in reports match finance_daily_v for the same range exactly.
- The assistant answers fees and events from live data, never from stored
  numbers.
- No personal data is stored or logged for assistant questions.
- Every CSV export writes an audit row.

Edge cases
- Range of 3 years and 1 day: 422.
- A month with no data: present with zeros, so charts have no gaps.
- Category made inactive: it disappears from the assistant's fee answer.
- Question in Bangla "ফি কত": matches the fees answer through its Bangla
  keywords.
- Question "hello": fallback and one unanswered row.
- Question of 501 characters: 422.
- Report requested by a role not listed: 403.

Non-functional rules
- With the sample data each report for 12 months answers in under 1 second
  uncached; the dashboard in under 300 ms uncached; the assistant in under
  50 ms.
- Plain UTF-8, LF line endings, no byte-order mark.

Tests (each inside a rolled-back transaction; data created by the test,
using dates far from today where totals matter, so sample data in staging
does not change the expected numbers - filter by test ids or a test-only
date range like 2031)
- dashboard: admin gets all five sections; finance gets members and money
  only; content_editor gets members, events and inbox, no money; member
  403; revenue this month equals posted minus reversed for test payments.
- membership-growth: test members joined in two months of 2031 show in the
  right months; an empty month shows zeros; the estimate flag is present.
- applications: counts by status and average days for approved test
  applications.
- revenue: totals by purpose and method; equal to finance_daily_v sums for
  the same range; group=day returns days.
- members-by-division: unknown division shown as "Not set".
- engagement: attendance rate for an ended test event with 4 confirmed and
  3 attended is 0.75.
- csv: each report's CSV has a header and an audit row is written; finance
  can export revenue but gets 403 on engagement.
- assistant: "how much is the fee" gets a live fee answer that changes when
  a test category fee changes; "renewal" matches renew; Bangla question
  matches fees; "hello" falls back and stores one unanswered row with no
  user or IP column filled; 21st question in a minute 429; admin test
  endpoint stores nothing; editing an answer writes audit.
All earlier backend tests must still pass.

Acceptance criteria
- pytest passes everything; counts of assistant_answers,
  assistant_unanswered and audit_logs are unchanged after the run.
- On the dev server with the sample data: /api/v1/admin/dashboard (signed in
  as super admin in a test client, or with a session made by a test helper)
  returns all sections; /api/v1/assistant/ask with "fees" returns the four
  fees.

Assumptions
- BE-09 is complete.
- Historical "active members at month end" is an estimate, because past
  status changes are only in the audit log, not in a history table.
- The assistant is keyword-based; an AI assistant would be a separate
  decision and step.
