# Plan: BE-06 Payments, receipts and refunds (specs/backend/06_finance.md)

Written 2026-11-26 from CLAUDE.md, specs/db/05_finance.md,
specs/db/08_notifications_contact_settings.md (receipts),
specs/db/10_integration_settings.md, specs/backend/04 and 05, the BE-06 spec
and the official SSLCommerz v4 documentation
(https://developer.sslcommerz.com/doc/v4/, one page with anchored sections;
read 2026-11-26). Host mapping as before: backend/ -> api/, /api/v1 -> /v1,
tests via python tools/test_api.py on dcenter_staging.

STATUS: the owner answered D1-D3 on 2026-11-26 with the recommended
choices (Settings page credentials; map onto DB-05 with no database change;
follow the SSLCommerz documentation where it differs). Sections 1-8 follow
those answers.

## 0. Where the spec meets the real schema (no database change)

| Spec | DB-05 / DB-08 here |
|---|---|
| payment_no PAY-YYYY-NNNNN | no column: the payment id (uuid) identifies a payment; value_a = payment id; SSLCommerz tran_id (sslcz_tran_id) is the public reference |
| provider sslcommerz / manual, method other/bkash/... | one column method: sslcommerz, bkash_manual, nagad_manual, rocket_manual, bank_manual, cash. The gateway's card_type / card_brand is kept in sslcz_card_type |
| provider_tran_id "DCAB"+20 | sslcz_tran_id (CHECK ^[A-Za-z0-9_-]{6,64}$; docs: tran_id up to 30) |
| status initiated | pending (sslcommerz, no val_id yet) |
| status pending_verification | pending with verified_by NULL: manual payments always; online payments held for high risk get note "held for review: high risk" and their sslcz_val_id |
| status cancelled | failed with failure_reason "cancelled by payer" / "abandoned (stale)" |
| decline | rejected with failure_reason (DB: rejected frees the transaction ID for reuse) |
| gateway_fee_poisha, validated_response | no columns: the validation answer (credentials removed) is stored as a gateway_events row, kind validation, linked to the payment |
| gateway_events event_type ipn / success_redirect / ... | kind ipn, redirect_success, redirect_fail, redirect_cancel; result applied/duplicate/rejected/error; signature_valid -> note "signature: valid/invalid/absent". payload_sha256 is UNIQUE: an identical repeated message is detected by ON CONFLICT and answered as a duplicate |
| receipts RCP-YYYY-NNNNN | receipts.receipt_no DEFAULT RCPT-YYYY-NNNNN (DB-08); the receipts guard only accepts a posted payment |
| payment_reversals, invoice -> refunded | refunds table (DB-05, append-only, approved_by, method sslcommerz/bkash/nagad/rocket/bank/cash, reference, reason); a paid invoice can never change (DB trigger), so "refunded" is derived: an invoice is shown as refunded when its posted payment has refunds summing to the amount. kind (refund/chargeback/correction) is the first word of reason |
| manual proof file | no column: stored at private/payment-proofs/<payment_id>/<uuid>.<ext>; the file route finds it by the payment id folder; the audit row keeps its sha256 |
| payer_reference 4..100 | external_txn_id CHECK ^[A-Za-z0-9-]{4,40}$ -> 422 for other input; DB partial unique (method, upper(external_txn_id)) WHERE status <> 'rejected' gives reference_used |
| invoice purposes renewal / upgrade | renewal_fee / upgrade_fee |
| redirect to /portal/finance | the website's member portal is /member: PUBLIC_BASE_URL/member?tab=finance&payment=... |
| "the app is not yet reachable from the internet" | api.dcaban.org is public (cPanel); callbacks work once deployed; tests still never call SSLCommerz |

## 1. Files
1. api/requirements.txt: httpx==0.28.1 (pinned, now a runtime package),
   reportlab==5.1.2.
2. api/app/core/config.py (new): gateway settings (section 9 D1), the
   sandbox/staging start-up guard.
3. api/app/integrations/__init__.py, sslcommerz.py (new): the only module
   that talks to SSLCommerz; httpx.Client with an injectable transport.
4. api/app/services/payment_service.py, fulfilment.py, receipt_pdf.py (new).
5. api/app/api/payments.py, sslcommerz_callbacks.py, member_finance.py,
   admin_finance.py (new); api/app/schemas/finance.py (new).
6. api/app/core/auth.py: origin_exempt(path) for exactly the four callback
   paths; main.py middleware uses it.
7. api/app/cli.py + api/jobs/membership_job.py -> generalised to
   jobs/run_job.py: cancel-stale-payments, reconcile-payments.
8. Tests: test_sslcommerz_client, test_payments_online, test_payments_manual,
   test_receipts, test_refunds, test_admin_finance, test_payment_jobs;
   conftest: autouse fixture that installs a MockTransport and makes any
   real network attempt fail the test.
9. api/.env.example (dummy values), main.py wiring, tools/deploy_api.py env.

## 2. Packages
- httpx==0.28.1: already installed (tests); now also the gateway client.
- reportlab==5.1.2: receipt PDFs with the built-in Helvetica font.

## 3. SSLCommerz fields (all from https://developer.sslcommerz.com/doc/v4/)
- Session: POST {base}/gwprocess/v4/api.php, form body. Sent: store_id,
  store_passwd, total_amount ("2000.00"), currency BDT, tran_id,
  success_url, fail_url, cancel_url, ipn_url, cus_name, cus_email,
  cus_phone, cus_add1 (city), cus_city, cus_postcode ("1000" unless known),
  cus_country Bangladesh, shipping_method NO, num_of_item 1, product_name,
  product_category, product_profile general, value_a = payment id.
  Read: status (SUCCESS/FAILED), GatewayPageURL, failedreason, sessionkey.
- IPN (POST to ipn_url): status, tran_id, val_id, amount, store_amount,
  currency, currency_type, currency_amount, card_type, card_brand,
  bank_tran_id, risk_level, risk_title, value_a, verify_sign, verify_key.
- Validation: GET {base}/validator/api/validationserverAPI.php?val_id=&
  store_id=&store_passwd=&v=1&format=json. Read: status (VALID, VALIDATED,
  INVALID_TRANSACTION), tran_id, val_id, amount, store_amount, currency,
  currency_type, currency_amount, bank_tran_id, card_type, card_brand,
  risk_level (0 safe, 1 high), value_a.
- Query by tran_id: GET {base}/validator/api/merchantTransIDvalidationAPI.php
  ?tran_id=&store_id=&store_passwd=&format=json. Read: APIConnect,
  no_of_trans_found, element[] with status (VALID, VALIDATED, PENDING,
  FAILED), val_id, amount, currency.
- Refund: GET same URL with bank_tran_id, refund_trans_id (new mandatory
  field since 24/02/2025), refund_amount, refund_remarks, refe_id,
  store_id, store_passwd, v=1, format=json. Read: APIConnect, status
  (success, failed, processing), refund_ref_id, errorReason.
The store password is only placed in the request body or query; httpx and
our logging never log request URLs (our request log is for incoming
requests only; httpx's own INFO logger is silenced for this module).

## 4. process() and post()
process(db, tran_id, val_id, event_id):
1. SELECT payment WHERE sslcz_tran_id = :t FOR UPDATE (none -> event
   rejected, stop).
2. status posted -> event duplicate, stop.
3. status failed/rejected -> event rejected, stop (a new attempt is a new
   payment).
4. validate(val_id); store the answer as gateway_events kind validation.
   Gateway error -> event error, payment unchanged (reconcile retries).
5. Checks: status VALID or VALIDATED; tran_id equal; currency (or
   currency_type) BDT; Decimal(amount) -> poisha == invoice total. Any
   failure -> payment failed (reason), event rejected, finance notified.
6. Invoice no longer open (paid by another payment) -> payment failed
   "invoice already paid", event rejected, finance notified to refund.
7. risk_level 1 -> payment stays pending with val_id, bank_tran_id,
   card_type and note "held for review: high risk"; event applied; finance
   notified. Finance verifies with the manual verify route.
8. post() inside a SAVEPOINT; on any exception (fulfilment raised, DB
   guard) the savepoint is rolled back, the payment stays pending, event
   rejected with the reason, finance notified.
9. commit.
post(db, payment, verified_by):
1. UPDATE payments SET status posted, posted_at now(), verified_by/at (manual
   and cash), sslcz_val_id etc. -> DB trigger locks the invoice, checks it is
   open and the amount equals the total, marks it paid.
2. INSERT receipts (payment_id) RETURNING receipt_no.
3. fulfilment.run(purpose, invoice) -> mark_application_paid /
   mark_renewal_paid / mark_upgrade_paid (they lock their own rows).
4. notify payer payment.receipt (is_mandatory); audit payment.posted.
Callers commit once; nothing of this is committed separately.

## 5. Status changes

| From | Event | To | Who |
|---|---|---|---|
| (new) | member starts online payment | payments pending (sslcommerz) | member |
| pending (sslcommerz) | gateway down at start | failed | system |
| pending (sslcommerz) | validated, safe | posted; invoice open -> paid | system (process) |
| pending (sslcommerz) | validated, risk 1 | pending + "held for review" | system |
| pending | validation mismatch / invoice already paid | failed | system |
| pending (sslcommerz) | fail / cancel redirect | failed | payer |
| pending (sslcommerz) | older than 2 h | failed "abandoned (stale)" | job |
| (new) | manual submission | pending (bkash/nagad/rocket/bank_manual) | member |
| pending | verify | posted; invoice -> paid | finance/admin |
| pending (manual) | decline | rejected | finance/admin |
| (new) | record cash | posted at once; invoice -> paid | finance/admin |
| posted | reverse | posted + refunds row (invoice shown refunded) | admin |

## 6. No real network in tests
conftest autouse fixture: sslcommerz.set_transport(MockTransport(handler))
per test; the default handler raises AssertionError("network call
attempted") for any request, so a test fails if code reaches the client
without a test-provided answer. The module also refuses to create a real
client while PYTEST_CURRENT_TEST is set. No test has gateway credentials
except dummy ones set by the fixture.

## 7. Commands run later
1. python tools/deploy_api.py --env --pip: code, reportlab, httpx pin into
   the app's virtualenv; env (D1); restarts the live API (owner's yes).
2. python tools/test_api.py: staging only; counts before/after; staging
   files folder listing before/after.
3. git commit.
No command calls SSLCommerz in this step.

## 8. Coverage
Every functional rule, edge case and test group of the spec maps to
sections 0, 3, 4 and 6 and to the seven test files; adaptations in
section 0 change names, not behaviour, except: "invoice refunded" is
derived (DB guard), payment_no is the payment id, and the refund needs
refund_trans_id (section 9).

## 9. Documentation differences and owner decisions

Differences between the SSLCommerz v4 documentation and the spec:
X1. verify_sign: the documentation does NOT describe the algorithm; it only
    shows verify_key as a comma-separated list of field names. The method
    used by SSLCommerz's own SDKs: take the fields named in verify_key, add
    store_passwd = md5(store password), sort by key, join as key=value&...,
    md5 the result and compare with verify_sign. Plan: implement that, and
    (as the spec already says) never decide on it alone.
X2. Refund API: a mandatory refund_trans_id (our own unique refund id) was
    added on 24/02/2025; the spec's refund(bank_tran_id, amount, remarks)
    lacks it. The docs also say the server's public IP must be registered
    with SSLCommerz for refunds, and a refund can answer "processing"
    (asynchronous); a refund status query API exists.
X3. Session API: cus_postcode and cus_add1 are listed as mandatory;
    num_of_item is required for some setups; the spec does not send them.
    total_amount must be 10.00 to 500000.00 BDT (life fee 25,000 is fine).
X4. card_type: the docs show bank names like "VISA-Dutch Bangla",
    "BKash", "DBBL Mobile Banking", "IBBL"; Nagad and Rocket names are not
    documented. card_brand ("VISA, MASTER, AMEX, IB or MOBILE BANKING") is
    more reliable for card vs internet banking. map_method uses both, by
    case-insensitive substring.
X5. Validation statuses are VALID, VALIDATED, INVALID_TRANSACTION (the
    docs' security checklist also mentions FAILED/CANCEL); only VALID and
    VALIDATED are accepted, as the spec says.
X6. The refund URL in the docs is the same path as the transaction query
    (merchantTransIDvalidationAPI.php), told apart by its parameters.

Owner decisions:
D1. Where the SSLCommerz store ID and password come from. On 2026-11-26 you
    decided (DB-10) that they are entered by the super admin on the admin
    Settings page and stored encrypted (sslcommerz.mode, store_id,
    store_password already exist). The BE-06 guide says .env.
    Recommended: keep the Settings page; config.py reads them from there,
    sslcommerz.mode = live is refused unless DCAB_ENV is production, and
    staging always uses the sandbox.
D2. Schema: map the guide onto the existing DB-05 tables as in section 0
    (no database change; the DB-05 money guards stay the single source of
    truth) - recommended - or add a new migration with the guide's columns
    and statuses.
D3. Follow the documentation where it differs (X1-X6) - recommended.
