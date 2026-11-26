-- DB-09 sample data 05: 120 events over two years (past and upcoming, members-only and
-- public, free and paid, 20 exactly full), about 25,000 registrations, attendance for past
-- events, 30 courses, 3,000 enrolments, and certificates for completed courses and for each
-- member's latest membership period. Registrations are made while the events are still
-- open (the registration triggers refuse closed events); the events then get their real
-- dates with UPDATE ... WHERE slug LIKE 'sample-event-%'. Staging only.

SELECT setseed(0.42);

-- Base32 code from a number (letters A-Z and digits 2-7), fixed length.
CREATE FUNCTION pg_temp.b32(p_n bigint, p_len integer) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
  SELECT string_agg(substr('ABCDEFGHIJKLMNOPQRSTUVWXYZ234567', 1 + ((p_n / (32 ^ i)::bigint) % 32)::integer, 1), ''
                    ORDER BY i DESC)
  FROM generate_series(0, p_len - 1) i
$$;

CREATE TEMP TABLE sample_active ON COMMIT DROP AS
SELECT row_number() OVER (ORDER BY m.member_no) AS rn, m.id AS member_id, m.user_id, m.display_name
FROM dcab.members m JOIN dcab.users u ON u.id = m.user_id
WHERE m.status = 'active' AND u.email ~ '^sample\.[0-9]+@example\.test$';

-- 1. Events, first with temporary future dates so registration is open.
INSERT INTO dcab.events (slug, title, summary, kind, audience, mode, venue_name, venue_address, city, division,
  online_url, starts_at, ends_at, capacity, fee_member_poisha, fee_public_poisha, cover_storage_key, status, published_at)
SELECT 'sample-event-' || k,
       'Sample ' || (ARRAY['Annual General Meeting','Data Center Summit','Cooling Workshop','Uptime Seminar',
                           'Members Networking Evening','Cloud Webinar','Committee Meeting','Industry Forum'])[1 + k % 8]
       || ' ' || k,
       'Sample event for testing the website.',
       (ARRAY['agm','conference','workshop','seminar','networking','webinar','meeting','other'])[1 + k % 8],
       CASE WHEN k % 3 = 0 THEN 'public' ELSE 'members_only' END,
       CASE k % 5 WHEN 0 THEN 'online' WHEN 1 THEN 'hybrid' ELSE 'in_person' END,
       CASE WHEN k % 5 <> 0 THEN 'Sample Convention Hall ' || (1 + k % 4) END,
       CASE WHEN k % 5 <> 0 THEN 'Sample Road ' || k || ', Dhaka' END,
       CASE WHEN k % 5 <> 0 THEN (ARRAY['Dhaka','Chattogram','Sylhet','Khulna'])[1 + k % 4] END,
       CASE WHEN k % 5 <> 0 THEN (ARRAY['dhaka','chattogram','sylhet','khulna'])[1 + k % 4] END,
       CASE WHEN k % 5 IN (0, 1) THEN 'https://meet.example.test/sample-event-' || k END,
       now() + interval '1 day', now() + interval '1 day 4 hours',
       CASE WHEN k % 6 = 0 THEN 50 WHEN k % 2 = 0 THEN 300 END,
       CASE WHEN k % 4 = 0 THEN 50000 ELSE 0 END,
       CASE WHEN k % 3 = 0 THEN (CASE WHEN k % 4 = 0 THEN 100000 ELSE 0 END) END,
       'sample-media/events/' || k || '.jpg', 'published', now() - interval '400 days'
FROM generate_series(1, 120) k;

-- 2. Registrations: members (50 for the full events, 240 for the others) and two guests
--    for each public event without a seat limit.
INSERT INTO dcab.event_registrations (event_id, user_id, member_id, ticket_code, status, fee_poisha, confirmed_at, created_at)
SELECT e.id, a.user_id, a.member_id, 'SAMPLE' || pg_temp.b32(row_number() OVER (ORDER BY k, i), 4),
       'confirmed', e.fee_member_poisha, now(), now()
FROM generate_series(1, 120) k
JOIN dcab.events e ON e.slug = 'sample-event-' || k
CROSS JOIN LATERAL generate_series(1, CASE WHEN k % 6 = 0 THEN 50 ELSE 240 END) i
JOIN sample_active a ON a.rn = ((k * 97 + i) % (SELECT count(*) FROM sample_active)) + 1;

INSERT INTO dcab.event_registrations (event_id, guest_name, guest_email, guest_phone, ticket_code, status, fee_poisha,
  confirmed_at)
SELECT e.id, 'Sample Guest ' || k || '-' || i, 'sample.guest.' || k || '.' || i || '@example.test',
       '+8801800' || lpad((k * 10 + i)::text, 6, '0'),
       'SAMPLG' || pg_temp.b32(k * 10 + i, 4), 'confirmed', e.fee_public_poisha, now()
FROM generate_series(1, 120) k
JOIN dcab.events e ON e.slug = 'sample-event-' || k
CROSS JOIN generate_series(1, 2) i
WHERE e.audience = 'public' AND e.capacity IS DISTINCT FROM 50;

-- 3. Real dates: one event every 6 days from a year ago; past ones are completed.
UPDATE dcab.events e
   SET starts_at = date_trunc('day', now()) - interval '365 days' + (x.k * 6) * interval '1 day' + interval '10 hours',
       ends_at   = date_trunc('day', now()) - interval '365 days' + (x.k * 6) * interval '1 day' + interval '14 hours',
       status = CASE WHEN x.k * 6 < 365 THEN 'completed' ELSE 'published' END,
       is_featured = (x.k * 6 >= 365 AND x.k % 10 = 0)
  FROM (SELECT id, split_part(slug, '-', 3)::integer AS k FROM dcab.events WHERE slug LIKE 'sample-event-%') x
 WHERE e.id = x.id AND e.slug LIKE 'sample-event-%';

-- 4. Attendance: about 70% of confirmed registrations of past events checked in.
INSERT INTO dcab.event_attendance (registration_id, checked_in_at, checked_in_by, method)
SELECT r.id, e.starts_at + interval '15 minutes',
       (SELECT id FROM dcab.users WHERE email = 'sample.staff.admin2@example.test'),
       CASE WHEN abs(hashtext(r.ticket_code)) % 4 = 0 THEN 'manual' ELSE 'qr_scan' END
FROM dcab.event_registrations r JOIN dcab.events e ON e.id = r.event_id
WHERE e.slug LIKE 'sample-event-%' AND e.ends_at < now() AND r.status = 'confirmed'
  AND abs(hashtext(r.ticket_code)) % 10 < 7;

-- 5. Courses: 30, half finished, half members-only.
INSERT INTO dcab.training_courses (slug, title, summary, cpd_points, duration_text, mode, starts_on, ends_on, capacity,
  fee_member_poisha, fee_public_poisha, cover_storage_key, status, published_at)
SELECT 'sample-course-' || j,
       'Sample ' || (ARRAY['Data Center Fundamentals','Cooling Design','Power Distribution','Network Operations',
                           'Physical Security','Cloud Migration'])[1 + j % 6] || ' ' || j,
       'Sample training course for testing the website.',
       5 + j % 16, (2 + j % 6) || ' weeks',
       (ARRAY['in_person','online','hybrid'])[1 + j % 3],
       current_date - 300 + j * 20, current_date - 300 + j * 20 + 42,
       CASE WHEN j % 5 = 0 THEN 100 END,
       CASE WHEN j % 3 = 0 THEN 200000 ELSE 0 END,
       CASE WHEN j % 2 = 0 THEN NULL ELSE 300000 END,
       'sample-media/courses/' || j || '.jpg',
       CASE WHEN current_date - 300 + j * 20 + 42 < current_date THEN 'completed' ELSE 'published' END,
       now() - interval '320 days'
FROM generate_series(1, 30) j;

-- 6. Enrolments: 100 per course. Finished courses: 60% completed, 20% failed, 20% withdrawn.
INSERT INTO dcab.training_enrolments (course_id, user_id, member_id, status, fee_poisha, enrolled_at, completed_at,
  cpd_points_awarded)
SELECT c.id, a.user_id, a.member_id, s.status, c.fee_member_poisha,
       c.starts_on::timestamptz - interval '7 days',
       CASE WHEN s.status = 'completed' THEN c.ends_on::timestamptz + interval '1 day' END,
       CASE WHEN s.status = 'completed' THEN c.cpd_points ELSE 0 END
FROM generate_series(1, 30) j
JOIN dcab.training_courses c ON c.slug = 'sample-course-' || j
CROSS JOIN generate_series(1, 100) i
JOIN sample_active a ON a.rn = ((j * 53 + i) % (SELECT count(*) FROM sample_active)) + 1
CROSS JOIN LATERAL (SELECT CASE WHEN c.status = 'published' THEN 'enrolled'
                                WHEN i % 10 < 6 THEN 'completed'
                                WHEN i % 10 < 8 THEN 'failed' ELSE 'withdrawn' END AS status) s;

-- 7. Certificates: one per completed enrolment, and one for each member's latest period.
INSERT INTO dcab.certificates (verify_code, kind, user_id, member_id, enrolment_id, title, recipient_name, issued_on,
  pdf_storage_key, pdf_sha256)
SELECT 'SAMPLET' || pg_temp.b32(row_number() OVER (ORDER BY t.completed_at, t.id), 9), 'training', t.user_id,
       t.member_id, t.id, 'Certificate of completion: ' || c.title, m.display_name, t.completed_at::date,
       'sample-certs/training/' || t.id || '.pdf', md5(t.id::text) || md5(c.id::text)
FROM dcab.training_enrolments t
JOIN dcab.training_courses c ON c.id = t.course_id
JOIN dcab.members m ON m.id = t.member_id
WHERE t.status = 'completed' AND c.slug LIKE 'sample-course-%';

INSERT INTO dcab.certificates (verify_code, kind, user_id, member_id, membership_period_id, title, recipient_name,
  issued_on)
SELECT 'SAMPLEM' || pg_temp.b32(row_number() OVER (ORDER BY p.period_start, p.id), 9), 'membership', m.user_id, m.id,
       p.id, 'Certificate of membership', m.display_name, p.period_start
FROM (SELECT DISTINCT ON (member_id) * FROM dcab.membership_periods WHERE status = 'active'
      ORDER BY member_id, period_start DESC) p
JOIN dcab.members m ON m.id = p.member_id
JOIN dcab.users u ON u.id = m.user_id
WHERE u.email ~ '^sample\.[0-9]+@example\.test$';
