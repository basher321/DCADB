-- DB-09 sample data 03: membership periods, invoices, posted payments, receipts,
-- 40 manual payments waiting for verification and 20 refunds (reversals).
-- Every posted payment goes through the payments_post trigger, which marks its
-- invoice paid. Staging only. INSERT-only.

SELECT setseed(0.42);

CREATE TEMP TABLE sample_staff ON COMMIT DROP AS
SELECT (SELECT id FROM dcab.users WHERE email = 'sample.staff.finance@example.test') AS finance_id,
       (SELECT id FROM dcab.users WHERE email = 'sample.staff.admin1@example.test') AS admin_id;

CREATE TEMP TABLE sample_m ON COMMIT DROP AS
SELECT m.id AS member_id, m.user_id, m.category_id, c.code, c.fee_poisha, m.joined_on, m.valid_until,
       split_part(split_part(u.email, '@', 1), '.', 2)::integer AS n, m.application_id
FROM dcab.members m
JOIN dcab.users u ON u.id = m.user_id
JOIN dcab.membership_categories c ON c.id = m.category_id
WHERE u.email ~ '^sample\.[0-9]+@example\.test$';

-- Periods: life members one open-ended period; others one per year since joining.
INSERT INTO dcab.membership_periods (member_id, category_id, period_start, period_end, fee_poisha, source, status, created_at)
SELECT s.member_id, s.category_id,
       (s.joined_on + make_interval(years => k))::date,
       CASE WHEN s.code = 'life' THEN NULL
            ELSE (s.joined_on + make_interval(years => k + 1) - interval '1 day')::date END,
       s.fee_poisha, CASE WHEN k = 0 THEN 'application' ELSE 'renewal' END, 'active',
       (s.joined_on + make_interval(years => k))::timestamptz
FROM sample_m s
CROSS JOIN LATERAL generate_series(0, CASE WHEN s.code = 'life' THEN 0
                                           ELSE ((s.valid_until - s.joined_on + 1) / 365) - 1 END) k;

-- Invoices: the application fee for every member, and a renewal fee for every later period.
INSERT INTO dcab.invoices (user_id, member_id, purpose, application_id, description, total_poisha, due_on, created_at)
SELECT s.user_id, s.member_id, 'application_fee', s.application_id, 'Membership application fee',
       s.fee_poisha, s.joined_on, (s.joined_on - 4)::timestamptz
FROM sample_m s;

INSERT INTO dcab.invoices (user_id, member_id, purpose, membership_period_id, description, total_poisha, due_on, created_at)
SELECT s.user_id, s.member_id, 'renewal_fee', p.id, 'Membership renewal ' || extract(year FROM p.period_start),
       p.fee_poisha, p.period_start, (p.period_start - 14)::timestamptz
FROM sample_m s
JOIN dcab.membership_periods p ON p.member_id = s.member_id AND p.source = 'renewal';

-- Posted payments, mixed methods: 60% SSLCommerz, 25% bKash, 10% bank, 5% cash.
INSERT INTO dcab.payments (invoice_id, method, amount_poisha, status, external_txn_id, sslcz_tran_id, sslcz_val_id,
  sslcz_card_type, submitted_by, verified_by, verified_at, posted_at, created_at)
SELECT i.id, x.method, i.total_poisha, 'posted',
       CASE WHEN x.method IN ('bkash_manual', 'bank_manual') THEN 'SAMPLE' || x.r END,
       CASE WHEN x.method = 'sslcommerz' THEN 'SAMPLE-TX-' || x.r END,
       CASE WHEN x.method = 'sslcommerz' THEN 'SAMPLE-VAL-' || x.r END,
       CASE WHEN x.method = 'sslcommerz' THEN (ARRAY['BKASH-BKash','NAGAD-Nagad','VISA-Dutch Bangla','MASTER-City Bank'])[1 + x.r % 4] END,
       i.user_id,
       CASE WHEN x.method <> 'sslcommerz' THEN st.finance_id END,
       CASE WHEN x.method <> 'sslcommerz' THEN i.created_at + interval '2 days' END,
       i.created_at + interval '2 days', i.created_at + interval '1 day'
FROM (SELECT i.*, row_number() OVER (ORDER BY i.created_at, i.id) AS rn
      FROM dcab.invoices i JOIN sample_m s ON s.user_id = i.user_id WHERE i.status = 'open') i
CROSS JOIN sample_staff st
CROSS JOIN LATERAL (SELECT i.rn AS r,
                           CASE WHEN i.rn % 20 < 12 THEN 'sslcommerz' WHEN i.rn % 20 < 17 THEN 'bkash_manual'
                                WHEN i.rn % 20 < 19 THEN 'bank_manual' ELSE 'cash' END AS method) x;

-- A receipt for every posted payment.
INSERT INTO dcab.receipts (payment_id, issued_at, created_at)
SELECT p.id, p.posted_at, p.posted_at
FROM dcab.payments p JOIN dcab.invoices i ON i.id = p.invoice_id JOIN sample_m s ON s.user_id = i.user_id
WHERE p.status = 'posted'
ORDER BY p.posted_at;

-- 40 members have next year's renewal waiting, paid by bKash and not yet verified.
INSERT INTO dcab.membership_periods (member_id, category_id, period_start, period_end, fee_poisha, source, status)
SELECT s.member_id, s.category_id, s.valid_until + 1, (s.valid_until + interval '1 year')::date, s.fee_poisha,
       'renewal', 'pending_payment'
FROM sample_m s
WHERE s.code <> 'life' AND s.valid_until >= current_date AND s.n % 250 = 1;

INSERT INTO dcab.invoices (user_id, member_id, purpose, membership_period_id, description, total_poisha, due_on)
SELECT s.user_id, s.member_id, 'renewal_fee', p.id, 'Membership renewal ' || extract(year FROM p.period_start),
       p.fee_poisha, p.period_start
FROM sample_m s JOIN dcab.membership_periods p ON p.member_id = s.member_id AND p.status = 'pending_payment';

INSERT INTO dcab.payments (invoice_id, method, amount_poisha, external_txn_id, payer_account, submitted_by, created_at)
SELECT i.id, 'bkash_manual', i.total_poisha, 'SAMPLEPEND' || s.n, '+88017000' || lpad(s.n::text, 5, '0'),
       i.user_id, now() - ((s.n % 5) || ' hours')::interval
FROM dcab.invoices i JOIN sample_m s ON s.user_id = i.user_id
WHERE i.status = 'open' AND i.purpose = 'renewal_fee';

-- 20 reversals: full refunds of 20 posted payments, approved by finance.
INSERT INTO dcab.refunds (payment_id, amount_poisha, reason, method, reference, approved_by, approved_at)
SELECT p.id, p.amount_poisha, 'Sample reversal: duplicate payment refunded',
       CASE p.method WHEN 'sslcommerz' THEN 'sslcommerz' WHEN 'bkash_manual' THEN 'bkash'
                     WHEN 'bank_manual' THEN 'bank' ELSE 'cash' END,
       'SAMPLE-REFUND-' || row_number() OVER (ORDER BY p.posted_at), st.finance_id, p.posted_at + interval '7 days'
FROM (SELECT p.* FROM dcab.payments p JOIN dcab.invoices i ON i.id = p.invoice_id JOIN sample_m s ON s.user_id = i.user_id
      WHERE p.status = 'posted' ORDER BY p.posted_at DESC LIMIT 20) p
CROSS JOIN sample_staff st;
