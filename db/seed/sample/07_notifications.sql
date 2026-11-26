-- DB-09 sample data 07: 100,000 notifications (10 per sample member, about 30% unread) and
-- 50,000 outbound messages in every status. Addresses are the sample users' own
-- @example.test emails and +88017000NNNNN phones. Staging only. INSERT-only.

SELECT setseed(0.42);

CREATE TEMP TABLE sample_users ON COMMIT DROP AS
SELECT split_part(split_part(email, '@', 1), '.', 2)::integer AS n, id, email, phone
FROM dcab.users WHERE email ~ '^sample\.[0-9]+@example\.test$' AND split_part(split_part(email, '@', 1), '.', 2)::integer <= 10000;

INSERT INTO dcab.notifications (user_id, kind, title, body, link_url, read_at, created_at)
SELECT u.id, x.kind, x.title, 'Sample notification text.', x.link,
       CASE WHEN (u.n + j) % 10 < 3 THEN NULL ELSE now() - ((j * 3) || ' days')::interval + interval '1 hour' END,
       now() - ((j * 3) || ' days')::interval - ((u.n % 24) || ' hours')::interval
FROM sample_users u
CROSS JOIN generate_series(1, 10) j
CROSS JOIN LATERAL (SELECT (ARRAY['application','payment','membership','event','training','certificate','notice','system'])[1 + j % 8] AS kind,
                           (ARRAY['Application update','Payment received','Membership renewed','Event reminder',
                                  'Course enrolment confirmed','Certificate issued','New notice','Account update'])[1 + j % 8] AS title,
                           (ARRAY['/member','/member/payments','/member','/events','/training','/member/certificates',
                                  '/news','/member'])[1 + j % 8] AS link) x;

INSERT INTO dcab.outbound_messages (channel, to_address, user_id, template, subject, body, status, attempts,
  next_attempt_at, sent_at, provider_message_id, last_error, created_at)
SELECT x.channel,
       CASE WHEN x.channel = 'email' THEN u.email ELSE u.phone END,
       u.id, x.template,
       CASE WHEN x.channel = 'email' THEN 'Sample message ' || j END,
       'Sample message body.', x.status,
       CASE x.status WHEN 'queued' THEN 0 WHEN 'failed' THEN 5 ELSE 1 END,
       now() - ((j * 7) || ' days')::interval,
       CASE WHEN x.status = 'sent' THEN now() - ((j * 7) || ' days')::interval + interval '1 minute' END,
       CASE WHEN x.status = 'sent' THEN 'sample-provider-' || u.n || '-' || j END,
       CASE WHEN x.status = 'failed' THEN 'Sample delivery failure' END,
       now() - ((j * 7) || ' days')::interval
FROM sample_users u
CROSS JOIN generate_series(1, 5) j
CROSS JOIN LATERAL (SELECT CASE WHEN (u.n + j) % 3 = 0 THEN 'sms' ELSE 'email' END AS channel,
                           (ARRAY['notice.new','payment.receipt','membership.renewal','event.reminder'])[1 + j % 4] AS template,
                           CASE WHEN (u.n + j) % 50 = 0 THEN 'failed' WHEN (u.n + j) % 50 = 1 THEN 'queued'
                                WHEN (u.n + j) % 50 = 2 THEN 'sending' WHEN (u.n + j) % 50 = 3 THEN 'cancelled'
                                ELSE 'sent' END AS status) x;
