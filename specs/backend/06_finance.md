# BE-06 Payments, receipts and refunds

Purpose
Collect payment for invoices online through SSLCommerz or manually with
staff verification, post each payment exactly once after proper
confirmation, issue receipts, record refunds, run what each payment unlocks
(application review, renewal, upgrade), and give finance staff their lists,
queue, totals and export, using the DB-05 tables and the BE-04 and BE-05
hand-off functions.

Scope
Exactly these files and changes, nothing else:
- backend/requirements.txt: move httpx from test-only to the main list
  (same pin); add reportlab, pinned with ==.
- backend/app/core/config.py: SSLCOMMERZ_STORE_ID,
  SSLCOMMERZ_STORE_PASSWORD, SSLCOMMERZ_SANDBOX (default true). The app
  refuses to start when SSLCOMMERZ_SANDBOX is false and DCAB_ENV is not
  production. Missing store ID or password only disables online payment
  (routes answer 503 code gateway_not_configured); the app still starts.
- backend/app/integrations/sslcommerz.py   init session, validate, query by
  tran_id, refund, verify_sign check, method mapping. The only file that
  talks to SSLCommerz.
- backend/app/services/payment_service.py  start, process, post, manual,
  verify, decline, cash, reverse, stale and reconcile jobs.
- backend/app/services/fulfilment.py       purpose -> hand-off registry.
- backend/app/services/receipt_pdf.py      receipt PDF with reportlab.
- backend/app/api/payments.py, sslcommerz_callbacks.py, member_finance.py,
  admin_finance.py
- backend/app/schemas/finance.py
- backend/app/core/auth.py: the origin check skips exactly the four
  /api/v1/payments/sslcommerz/* callback routes (they are posted by the
  gateway or the browser coming back from it).
- backend/app/cli.py: add cancel-stale-payments and reconcile-payments.
- backend/tests/test_sslcommerz_client.py, test_payments_online.py,
  test_payments_manual.py, test_receipts.py, test_refunds.py,
  test_admin_finance.py, test_payment_jobs.py
- Additions to .env.example (dummy values only).
- main.py wiring only.
No events or training fees (BE-07 registers its own fulfilment), no
frontend, no nginx, no database change. No test ever calls the real
SSLCommerz; every test uses an httpx MockTransport.

Contract
Before writing sslcommerz.py, read the official SSLCommerz developer
documentation (the v4 session API, IPN, validation API, transaction query by
tran_id, and refund API) and follow it exactly. Where it differs from this
spec, stop and tell me.

1. SSLCommerz client (app/integrations/sslcommerz.py)
   - Base URL: https://sandbox.sslcommerz.com when SSLCOMMERZ_SANDBOX, else
     https://securepay.sslcommerz.com. Timeout 15 seconds. Store password is
     never logged, returned or saved; request URLs containing it are never
     logged.
   - Amounts are sent as decimal strings made from poisha with integer
     arithmetic (200000 -> "2000.00"); amounts received are parsed with
     decimal.Decimal and turned into poisha; never float.
   - init_session(payment, invoice, customer) sends total_amount, currency
     BDT, tran_id, success_url, fail_url, cancel_url and ipn_url
     (PUBLIC_BASE_URL + /api/v1/payments/sslcommerz/success|fail|cancel|ipn),
     customer name, email, phone, city (or "Dhaka"), country Bangladesh,
     shipping_method NO, product_name = invoice description,
     product_category "Membership" or "Event", product_profile general,
     value_a = payment_no. Returns GatewayPageURL or raises GatewayError.
   - validate(val_id) calls the validation API and returns the parsed
     answer.
   - query_by_tran_id(tran_id) and refund(bank_tran_id, amount, remarks).
   - verify_sign(form) checks verify_sign against verify_key fields and
     md5 of the store password as the documentation describes; returns true
     or false.
   - map_method(card_type): bKash -> bkash, Nagad -> nagad, Rocket or DBBL
     mobile -> rocket, VISA, MASTER, AMEX and other cards -> card, internet
     banking names -> internet_banking, anything else -> other.
2. Starting an online payment
   POST /api/v1/payments/invoices/{invoice_id}/sslcommerz (require_user;
   invoice belongs to the user; else 404)
   - Invoice must be open: else 409 code invoice_not_open.
   - Creates a payments row: payment_no PAY-YYYY-NNNNN, provider
     sslcommerz, method other (set on confirmation), status initiated,
     amount = invoice total, provider_tran_id "DCAB" + 20 random A-Z0-9
     characters. Commits, then calls init_session.
   - On success: 200 {"gateway_url": ...}. On GatewayError: payment set to
     failed with failure_reason; 502 code gateway_unavailable.
3. Gateway callbacks (no login, no origin check, form posts)
   POST /api/v1/payments/sslcommerz/ipn       -> 200 "OK" text always
   POST /api/v1/payments/sslcommerz/success   -> 303 to PUBLIC_BASE_URL
                                                 /portal/finance?payment=
                                                 success|pending|failed
   POST /api/v1/payments/sslcommerz/fail      -> 303 ...?payment=failed
   POST /api/v1/payments/sslcommerz/cancel    -> 303 ...?payment=cancelled
   Each one first stores a gateway_events row (event_type ipn,
   success_redirect, fail_redirect or cancel_redirect; payload = the form
   with store password and any field named like pass or secret removed;
   signature_valid = verify_sign result). ipn and success then call
   process(tran_id, val_id). fail and cancel set an initiated payment to
   failed or cancelled (never touch a posted one).
4. process(tran_id, val_id) - the only way an online payment is posted
   - Finds the payment by provider_tran_id and locks it (FOR UPDATE).
     Unknown tran_id: event result rejected.
   - Already posted: event result duplicate; nothing else changes.
   - Calls validate(val_id). Accept only when: status VALID or VALIDATED,
     tran_id equal, currency BDT (or currency_type BDT as documented),
     amount equal to the invoice total exactly. Otherwise payment failed
     with a reason, event result rejected, and a notification to finance
     users ("Online payment could not be confirmed: <payment_no>").
   - risk_level 1 (high risk): payment pending_verification with the reason
     "held for review: high risk"; event result applied; finance is
     notified; no posting yet.
   - Otherwise post(...) with method from map_method(card_type), val_id,
     bank_tran_id, gateway_fee_poisha = amount - store_amount when given,
     validated_response = the answer without any credential fields.
   - An invalid verify_sign alone does not post or reject; the validation
     answer decides; the event keeps signature_valid false for review.
5. post(conn, payment, verified_by=None) - shared by online, manual and cash
   - One transaction: payment posted with posted_at; invoice paid with
     paid_at; receipts row RCP-YYYY-NNNNN; fulfilment for the invoice
     purpose (application_fee -> mark_application_paid, renewal ->
     mark_renewal_paid, upgrade -> mark_upgrade_paid; other purposes ->
     whatever is registered, nothing if none); notification and queued
     email payment.receipt (is_mandatory); audit payment.posted (actor =
     verified_by or NULL for the system).
   - If fulfilment fails, the whole transaction rolls back and the payment
     stays unposted, so money and membership never disagree; process()
     then records the event as rejected and alerts finance.
6. Manual and cash payments
   POST /api/v1/payments/invoices/{invoice_id}/manual (require_user; owner;
   multipart: method one of bkash, nagad, rocket, bank_transfer;
   payer_reference 4..100; payer_account up to 40; proof optional JPEG, PNG
   or PDF up to 5 MB, stored under private/payment-proofs/<payment_id>/)
   - Invoice open, else 409 invoice_not_open. Same method and reference
     already pending or posted: 409 code reference_used.
   - Creates payment provider manual, status pending_verification. Audit
     payment.manual_submitted. Finance users get a notification. 201.
   Admin routes, require_roles("finance") (admin and super_admin pass):
   GET  /api/v1/admin/payments?status=&method=&provider=&from=&to=&q=&page=
   GET  /api/v1/admin/payments/{id} - with invoice, events and proof link.
   GET  /api/v1/files/payment-proofs/{payment_id} - finance only; same
        download headers as BE-04.
   POST /api/v1/admin/payments/{id}/verify - pending_verification only;
        sets verified_by and posts with post(...).
   POST /api/v1/admin/payments/{id}/decline {reason 5..300} -> failed with
        the reason; the member is notified. Audit payment.declined.
   POST /api/v1/admin/invoices/{id}/record-cash {reference 4..100} -> a
        manual payment, method cash, posted at once by the acting finance
        user. Audit.
7. Refunds (require_roles("admin"))
   POST /api/v1/admin/payments/{id}/reverse {kind: refund|chargeback|
   correction, reason 5..500}
   - Payment must be posted and not reversed: else 409 code not_reversible.
   - For an sslcommerz refund: call refund() first; on error 502
     gateway_unavailable and nothing written; on success keep the refund
     reference.
   - Insert payment_reversals (full amount, approved_by = admin), invoice
     -> refunded, member notified, audit payment.reversed.
   - A reversal does not undo the membership automatically; the admin
     decides separately (for example rejects the application or suspends
     the member).
8. Member finance (require_user)
   GET /api/v1/me/invoices - from member_payments_v for this user, newest
     first, with amount_display.
   GET /api/v1/me/invoices/{id} - one, with its payments.
   GET /api/v1/me/receipts/{receipt_no}.pdf - only the owner (or finance);
     the PDF is made on first request with reportlab (association name,
     receipt and payment numbers, date in Dhaka, member name and number,
     description, amount written as "Tk 2,000.00" because the built-in PDF
     fonts have no taka sign, method, "Paid"), saved under
     private/receipts/<year>/<receipt_no>.pdf, and its key and sha256
     stored once; later requests serve the stored file.
9. Finance admin reports (require_roles("finance"))
   GET /api/v1/admin/invoices?status=&purpose=&from=&to=&q=&page=
   GET /api/v1/admin/finance/summary - this month (Dhaka): received, reversed,
     net (poisha), payments pending verification, open invoices count; and
     the last 8 months' net totals for the chart.
   GET /api/v1/admin/finance/daily?from=&to= - rows of finance_daily_v
     (at most 366 days).
   GET /api/v1/admin/finance/payments.csv?from=&to= - posted payments and
     reversals in the range, UTF-8 CSV with a header row; amounts as plain
     taka with two decimals made from poisha. Audit finance.exported.
10. Jobs (cli.py; refuse unless the database is DCAB_EXPECTED_DB)
   - cancel-stale-payments: initiated payments older than 2 hours ->
     cancelled. Prints the count.
   - reconcile-payments: for sslcommerz payments still initiated after 30
     minutes and less than 48 hours, call query_by_tran_id; when the
     gateway says valid, run process() with the returned val_id. Prints
     counts of posted, still pending and failed.

Functional rules
- An online payment is posted only after the validation API confirms it,
  with the exact amount, the right tran_id and BDT. A redirect or IPN on its
  own is never proof.
- Every payment is posted at most once; repeated callbacks are logged as
  duplicate and change nothing.
- Posting, the receipt, the fulfilment, the notification and the audit row
  commit together or not at all.
- Money is poisha end to end; strings for the gateway are made with integer
  maths and parsed with Decimal.
- Staging always uses the SSLCommerz sandbox; live credentials can only be
  used when DCAB_ENV is production.
- The store password never appears in a log, response, file, table or
  error.
- Manual payments need a person in finance (or admin) to verify them; the
  same transaction ID cannot be used twice.
- Members see only their own invoices, receipts and proof files.

Edge cases
- IPN and success redirect arrive at the same moment: the payment row lock
  makes one post it; the other is logged duplicate.
- Validation says VALID but amount 1999.99 for a 2000.00 invoice: rejected,
  finance alerted.
- Gateway down when starting: 502 and the payment failed; the member can
  try again (a new payment row).
- Member opens two payment tabs and pays twice: the first is posted; the
  second validation finds the invoice already paid, so posting is refused
  by the database (one posted payment per invoice); the second payment is
  set failed with reason "invoice already paid" and finance is alerted to
  refund it.
- Callback for an unknown tran_id: logged rejected; 200 to the gateway.
- Fulfilment hand-off raises (for example the application was withdrawn):
  nothing is posted; finance alerted.
- Refund API fails: no reversal is written.
- reconcile-payments run twice: the second finds nothing new to post.

Non-functional rules
- Callback routes answer within 5 seconds (one validation call).
- Finance lists answer in under 300 ms with the sample data; the CSV for one
  month in under 5 seconds.
- Plain UTF-8, LF line endings, no byte-order mark.

Tests (each inside a rolled-back transaction; temporary STORAGE_ROOT;
SSLCommerz replaced by an httpx MockTransport that returns documented
answers; no network)
- client: poisha 200000 -> "2000.00"; "2000.00" -> 200000; "1999.99" ->
  199999; float input raises TypeError; map_method for bKash, Nagad, VISA,
  an unknown name; verify_sign true for a correctly signed form and false
  for a changed amount; a log captured during init contains no store
  password.
- start: other user's invoice 404; paid invoice 409; gateway answer FAILED
  gives 502 and a failed payment; success returns gateway_url and an
  initiated payment with a DCAB tran_id.
- process: VALID with the right amount posts the payment, pays the invoice,
  creates a receipt, moves an application from payment_pending to
  under_review, queues payment.receipt, writes audit; the same IPN again is
  logged duplicate with nothing else changed; wrong amount rejected and
  finance notified; risk_level 1 gives pending_verification; unknown
  tran_id logged rejected; second payment for an already paid invoice is
  set failed with "invoice already paid".
- callbacks: success redirects 303 to /portal/finance?payment=success; fail
  and cancel set the payment and redirect; payloads in gateway_events have
  no store password; the origin check does not block these four routes but
  still blocks other POSTs from https://evil.example.
- fulfilment: renewal invoice paid extends valid_until; upgrade invoice paid
  changes category; a hand-off that raises leaves the payment unposted.
- manual: submit with proof; same reference again 409; member cannot verify
  (403); finance verifies -> posted, receipt, notification; decline with
  reason -> failed and member notified; record-cash posts at once with
  verified_by.
- receipts: owner downloads a PDF (starts with %PDF-); the second download
  serves the stored file without regenerating; another member gets 404.
- refunds: finance cannot reverse (403); admin reverses a manual payment
  (invoice refunded); sslcommerz refund calls the mocked refund API and
  stores its reference; refund API error writes nothing; second reverse 409.
- admin finance: summary totals for test payments; daily over 366 days 422;
  CSV has a header and the right rows and amounts; export writes an audit
  row.
- jobs: stale initiated payment cancelled, a posted one untouched;
  reconcile posts a payment whose mocked query says VALID, and a second run
  posts nothing.
- config: SSLCOMMERZ_SANDBOX false with DCAB_ENV staging refuses to start.
All earlier backend tests must still pass.

Acceptance criteria
- pytest passes everything; counts of invoices, payments, receipts,
  payment_reversals, gateway_events, notifications, outbound_messages and
  audit_logs are unchanged after the run; nothing new in the real
  STORAGE_ROOT; no network call to sslcommerz.com was made (the tests fail
  if one is attempted).
- No file in the project contains a store ID or password; .env.example has
  dummy values only.

Assumptions
- BE-05 is complete; the hand-off functions from BE-04 and BE-05 exist.
- SSLCommerz sandbox credentials are in .env when the real sandbox test runs
  in the deployment step; this step's tests do not need them.
- Refunds are always for the full amount.
- Event and training fees will register their own fulfilment in BE-07.
- Receipts show "Tk" instead of the taka sign in the PDF; the website shows
  ৳.
