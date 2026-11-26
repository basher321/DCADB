# DB-05 Finance: invoices, payments, refunds, gateway log

Gateway decision (2026-11-26): SSLCommerz (covers bKash, Nagad, Rocket,
cards, internet banking) plus manual payments, where the payer types a bKash,
Nagad, Rocket or bank transaction ID and finance staff verify it.

Purpose
Store what each person owes (invoices for application, membership, renewal,
upgrade, event and training fees), how it was paid, refunds, and every message
received from SSLCommerz, with the money rules enforced by the database so a
bug in the backend cannot count a payment twice or change a posted payment.

Scope
- db/migrations/0010_finance.sql   helper dcab.next_doc_no, four tables,
                                   triggers, guards, indexes, grants.
- db/tests/05_finance/t01..t13.sql
No change to earlier migrations. No gateway credentials anywhere in the
database or the repository (store id and password live only in the server
environment of the API).

Contract (schema dcab; CLAUDE.md conventions; money is bigint _poisha)

dcab.next_doc_no(p_prefix text, p_scope text, p_width integer) RETURNS text:
<prefix>-<year in Asia/Dhaka>-<next_number('<scope>:<year>') padded to at
least p_width>. EXECUTE to dcenter_app.

1. invoices
   id; invoice_no text NOT NULL UNIQUE DEFAULT next_doc_no('INV','invoice',5),
   CHECK '^INV-[0-9]{4}-[0-9]{5,}$'; user_id NOT NULL FK users; member_id
   NULL FK members; purpose CHECK in (application_fee, membership_fee,
   renewal_fee, upgrade_fee, event_fee, training_fee, donation, other);
   application_id NULL FK membership_applications; membership_period_id NULL
   FK membership_periods; change_request_id NULL FK
   membership_change_requests; description text NOT NULL 2..300;
   total_poisha bigint NOT NULL > 0; status DEFAULT 'open' CHECK in (open,
   paid, cancelled); due_on date NULL; paid_at, cancelled_at timestamptz
   NULL; cancel_reason text NULL <= 300; created_by NULL FK users;
   created_at, updated_at.
   CHECK purpose application_fee -> application_id; membership_fee and
   renewal_fee -> membership_period_id; upgrade_fee -> change_request_id.
   CHECK (status = 'paid') = (paid_at IS NOT NULL);
   CHECK (status = 'cancelled') = (cancelled_at IS NOT NULL).
   Partial UNIQUE WHERE status IN (open, paid) on application_id, on
   membership_period_id, on change_request_id: one live invoice per source.
   Trigger invoices_guard: a new invoice must be open; an invoice becomes
   paid only from the payment-posting trigger ('invoice is paid only by a
   posted payment'); a paid invoice never changes ('paid invoice cannot
   change').

2. payments
   id; invoice_id NOT NULL FK invoices; method CHECK in (sslcommerz,
   bkash_manual, nagad_manual, rocket_manual, bank_manual, cash);
   amount_poisha bigint NOT NULL > 0; status DEFAULT 'pending' CHECK in
   (pending, posted, failed, rejected); external_txn_id text NULL
   '^[A-Za-z0-9-]{4,40}$' (manual transaction ID); payer_account text NULL
   <= 40; sslcz_tran_id text NULL UNIQUE '^[A-Za-z0-9_-]{6,64}$';
   sslcz_val_id text NULL UNIQUE <= 100; sslcz_bank_tran_id text NULL <= 100;
   sslcz_card_type text NULL <= 60; submitted_by, verified_by NULL FK users;
   verified_at, posted_at timestamptz NULL; failure_reason text NULL <= 300;
   note text NULL <= 500; created_at, updated_at.
   CHECKs: (method = 'sslcommerz') = (sslcz_tran_id IS NOT NULL); manual
   methods need external_txn_id; posted sslcommerz needs sslcz_val_id; posted
   non-gateway payment needs verified_by and verified_at; (status = 'posted')
   = (posted_at IS NOT NULL); failed or rejected needs failure_reason.
   Partial UNIQUE (method, upper(external_txn_id)) WHERE external_txn_id IS
   NOT NULL AND status <> 'rejected': a transaction ID is used once.
   Partial UNIQUE (invoice_id) WHERE status = 'posted': an invoice is paid
   once.
   Trigger payments_post: a posted payment never changes ('posted payment
   cannot change'); when a payment becomes posted it locks its invoice, which
   must be open ('invoice is not open') and its total must equal the amount
   ('payment amount must equal invoice total'); the invoice then becomes paid
   with paid_at = posted_at.

3. refunds  (a new, approved, unchangeable record)
   id; payment_id NOT NULL FK payments; amount_poisha bigint NOT NULL > 0;
   reason text NOT NULL 3..500; method CHECK in (sslcommerz, bkash, nagad,
   rocket, bank, cash); reference text NULL <= 100; approved_by NOT NULL FK
   users; approved_at timestamptz NOT NULL DEFAULT now(); created_at.
   Trigger refunds_check: locks the payment, which must be posted ('payment
   is not posted'); all refunds of it together may not exceed its amount
   ('refund exceeds payment'). Trigger refunds_append_only: UPDATE or DELETE
   raises 'refunds is append-only'.

4. gateway_events  (every SSLCommerz message)
   id; provider text NOT NULL DEFAULT 'sslcommerz' CHECK in (sslcommerz);
   kind CHECK in (ipn, validation, redirect_success, redirect_fail,
   redirect_cancel); tran_id text NULL <= 64; val_id text NULL <= 100;
   payload jsonb NOT NULL (object); payload_sha256 text NOT NULL UNIQUE (64
   hex: the same message is stored once); remote_ip inet NULL; received_at
   timestamptz NOT NULL DEFAULT now(); result text NOT NULL DEFAULT
   'pending' CHECK in (pending, applied, duplicate, rejected, error);
   processed_at timestamptz NULL; payment_id NULL FK payments; note text NULL
   <= 500; created_at, updated_at.
   CHECK (result = 'pending') = (processed_at IS NULL).
   Trigger gateway_events_append_only: DELETE, any change to the received
   message, or a second processing raises 'gateway_events is append-only';
   the processing fields may be filled once.

Grants and guards: default privileges (SELECT, INSERT, UPDATE); no DELETE;
_guard_truncate and _guard_owner_only on all four tables.

Tests (db/tests/05_finance)
- t01 columns of the four tables.
- t02 money: every column named *_poisha in dcab is bigint; no numeric, real,
  double precision or money column anywhere in dcab.
- t03 invoice CHECKs (missing source link per purpose, total 0, paid without
  paid_at, bad invoice_no); new invoice gets INV-<year>-NNNNN; insert as paid
  fails.
- t04 one live invoice per application / period / change request; after
  cancelling, a new one is allowed.
- t05 posting: wrong amount fails; posting marks the invoice paid; a second
  posted payment fails; changing a paid invoice fails; marking an invoice
  paid by hand fails.
- t06 a posted payment cannot change.
- t07 manual and gateway rules: missing transaction ID, posted manual without
  verifier, duplicate transaction ID (any letter case) fail; the ID can be
  reused after the first is rejected; sslcommerz without tran_id, posted
  without val_id, duplicate tran_id fail.
- t08 refunds: on a pending payment fails; more than the amount fails;
  partial refunds up to the amount succeed, one more fails; UPDATE fails.
- t09 gateway events: duplicate message fails; processing once succeeds; a
  second processing or a payload change fails.
- t10 no column in dcab looks like a stored secret (password, secret,
  api_key, store_pass) except columns ending in _hash and the timestamp
  users.password_changed_at.
- t11 insufficient_privilege on DELETE and TRUNCATE ... CASCADE of all four.
- t12 updated_at on invoices, payments, gateway_events.
- t13 index plans: a user's invoices, open invoices by due date, payment by
  sslcz_tran_id, manual payment by transaction ID, finance review queue
  (pending payments), gateway events by tran_id.
Regression: all earlier folders.

Acceptance: staging dry run shows only 0010 pending; all folders pass; 0
invoices, payments, refunds, gateway events afterwards. Commit, then live.
