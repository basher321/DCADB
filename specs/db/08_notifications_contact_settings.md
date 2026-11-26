# DB-08 Site settings, receipts, notifications, contact and reporting views

Origin (2026-11-26)
The step-8 guide was not provided in this project; DB-09 needs what it adds
(notifications, outbound messages, contact messages, receipts, leadership_v,
member_payments_v, finance_daily_v and site settings for the home page
"Member benefits" and "Our portal" blocks and contact details). This spec
was written from the descriptions in the step 7 and step 9 guides. If the
original step-8 guide differs, the differences go in a new migration.

Purpose
Store admin-editable site settings, a receipt for every posted payment, the
member portal's notifications, the email/SMS sending queue and the public
contact form, plus the read-only views the Leadership page, the member
Payments tab and the finance dashboard use.

Scope
- db/migrations/0013_notifications_contact_settings.sql
- db/tests/08_notifications_contact_settings/t01..t12.sql
No change to earlier migrations. No gateway, SMTP or SMS credentials in the
database (they live in the API's server environment).

Contract (schema dcab; CLAUDE.md conventions; guards from 03c on every table)

1. site_settings  key text UNIQUE '^[a-z][a-z0-9_.]{1,60}$'; value jsonb NOT
   NULL; description <= 300; is_public boolean DEFAULT true; updated_by FK
   users NULL; created_at, updated_at.
   Starting rows (ON CONFLICT DO NOTHING): home.member_benefits (6 cards),
   home.member_benefits_badge (2 lines), home.portals (3 cards) - text and
   icons word for word from Data-Center-Association-Bangladesh.html /
   web/src/lib/data.ts; contact {"address": "Dhaka, Bangladesh", "email":
   null, "phone": null} (the reference has only placeholders); social
   {"linkedin": DCAB's LinkedIn page}.

2. receipts  payment_id UNIQUE FK payments; receipt_no DEFAULT
   next_doc_no('RCPT','receipt',5), '^RCPT-[0-9]{4}-[0-9]{5,}$', UNIQUE;
   issued_at; pdf_storage_key / pdf_sha256 (both or neither); created_at,
   updated_at. Trigger receipts_guard: only for a posted payment ('payment
   is not posted'); never deleted; an UPDATE may only fill the PDF once
   ('receipts is append-only').

3. notifications  user_id FK; kind CHECK in (application, payment,
   membership, event, training, certificate, notice, system); title 1..200;
   body <= 2000; link_url https:// or /; read_at NULL; created_at,
   updated_at. Indexes (user_id, created_at DESC); (user_id) WHERE read_at
   IS NULL.

4. outbound_messages  channel CHECK in (email, sms); to_address (email
   pattern for email, +8801XXXXXXXXX for sms); user_id, notification_id FK
   NULL; template '^[a-z0-9_.]{2,60}$' NULL; subject 1..200 (required for
   email); body 1..20000; status CHECK in (queued, sending, sent, failed,
   cancelled) DEFAULT queued; attempts 0..20; next_attempt_at; sent_at
   (exactly when sent); provider_message_id <= 120; last_error (required
   when failed); created_at, updated_at. Index (status, next_attempt_at).

5. contact_messages  name 2..120; email (pattern); phone NULL (+8801...);
   subject 2..200; message 2..5000; status CHECK in (new, in_progress,
   replied, closed, spam) DEFAULT new; assigned_to FK users NULL; replied_at
   (required when replied); ip inet; user_agent <= 500; created_at,
   updated_at. Index (status, created_at DESC).

Views
- site_settings_public_v: key, value, updated_at of public settings.
- leadership_v: committee_name, person_id, full_name, position,
  position_label, position_rank, position_order, designation, bio,
  photo_storage_key, public_email, public_phone of the active central
  committee, in serial order.
- member_payments_v: user_id, member_id, invoice_id, invoice_no, purpose,
  description, total_poisha, invoice_status, due_on, paid_at, created_at,
  payment_id, payment_method, payment_amount_poisha, posted_at, receipt_no,
  receipt_pdf_storage_key.
- finance_daily_v: day (Asia/Dhaka), method, payments_count, amount_poisha
  (bigint) of posted payments. Index payments_posted_day_idx on the Dhaka
  date of posted_at WHERE status = 'posted'.

Grants: default privileges; no DELETE or TRUNCATE for the app.

Tests (db/tests/08_notifications_contact_settings)
t01 columns; t02 starting settings; t03 settings key CHECK and public view
hides private settings; t04 receipts rules; t05 notification CHECKs and the
unread count; t06 outbound message CHECKs; t07 contact message CHECKs;
t08 leadership_v shows only the active central committee in serial order;
t09 member_payments_v and finance_daily_v include a new posted payment;
t10 no DELETE/TRUNCATE for the app; t11 updated_at; t12 index plans
(newest notifications, unread count, sending queue, contact inbox, last 30
days of finance_daily_v, a user's payments).
Regression: all earlier folders.

Acceptance: staging dry run shows only 0013 pending; all folders pass;
commit; live.
