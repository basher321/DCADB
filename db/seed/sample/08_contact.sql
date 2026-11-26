-- DB-09 sample data 08: 2,000 contact form messages in every status. Senders are made up
-- (@example.test). Staging only. INSERT-only.

SELECT setseed(0.42);

INSERT INTO dcab.contact_messages (name, email, phone, subject, message, status, assigned_to, replied_at, ip, user_agent,
  created_at)
SELECT 'Sample Visitor ' || c, 'sample.visitor.' || c || '@example.test',
       CASE WHEN c % 2 = 0 THEN '+8801900' || lpad(c::text, 6, '0') END,
       (ARRAY['Membership question','Event sponsorship','Training enquiry','Media request','Partnership'])[1 + c % 5],
       'Sample message text from the contact form.',
       x.status,
       CASE WHEN x.status IN ('in_progress', 'replied', 'closed')
            THEN (SELECT id FROM dcab.users WHERE email = 'sample.staff.admin2@example.test') END,
       CASE WHEN x.status IN ('replied', 'closed') THEN now() - ((c % 300) || ' days')::interval + interval '1 day' END,
       ('198.51.100.' || (c % 250 + 1))::inet, 'Sample browser',
       now() - ((c % 300) || ' days')::interval
FROM generate_series(1, 2000) c
CROSS JOIN LATERAL (SELECT (ARRAY['new','in_progress','replied','closed','spam'])[1 + c % 5] AS status) x;
