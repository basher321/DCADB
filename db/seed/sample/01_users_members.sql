-- DB-09 sample data 01: 5 staff users, 10,000 member users, 300 applicant users,
-- 10,000 members and their digital ID cards. Made-up people only: emails end in
-- @example.test, phones are +88017000NNNNN, codes start with SAMPLE. The password
-- hash is a fixed argon2id-format string of a secret nobody has, so no sample
-- account can sign in. Staging only (db/seed/load_sample.sh). INSERT-only.

SELECT setseed(0.42);

-- Staff: one per staff role plus a second admin.
INSERT INTO dcab.users (email, full_name, password_hash, role, status, email_verified_at)
SELECT 'sample.staff.' || r.label || '@example.test', r.full_name,
       '$argon2id$v=19$m=65536,t=3,p=4$U0FNUExFLU5PLUxPR0lO$c2FtcGxlLWFjY291bnQtd2l0aG91dC1rbm93bi1wYXNzd29yZA',
       r.role, 'active', now() - interval '400 days'
FROM (VALUES ('superadmin', 'Sample Super Admin', 'super_admin'),
             ('admin1', 'Sample Admin One', 'admin'),
             ('admin2', 'Sample Admin Two', 'admin'),
             ('finance', 'Sample Finance Officer', 'finance'),
             ('editor', 'Sample Content Editor', 'content_editor')) r (label, full_name, role);

-- 10,000 member users (n 1..10000) and 300 applicant users (n 10001..10300).
INSERT INTO dcab.users (email, full_name, phone, password_hash, role, status, email_verified_at, created_at)
SELECT 'sample.' || n || '@example.test',
       (ARRAY['Abdul','Ayesha','Farhan','Nusrat','Rafiq','Sadia','Tanvir','Mitu','Kamrul','Shirin','Imran','Ruma',
              'Sabbir','Tania','Arif','Lima','Habib','Jannat','Mahmud','Sumaiya','Rakib','Nadia','Shakil','Fahima'])
         [1 + (n * 7) % 24]
       || ' ' ||
       (ARRAY['Rahman','Hossain','Islam','Ahmed','Akter','Chowdhury','Khan','Uddin','Sarker','Begum','Mia','Alam',
              'Haque','Karim','Das','Roy','Sultana','Bhuiyan','Talukder','Mollah'])[1 + (n * 13) % 20],
       '+88017000' || lpad(n::text, 5, '0'),
       '$argon2id$v=19$m=65536,t=3,p=4$U0FNUExFLU5PLUxPR0lO$c2FtcGxlLWFjY291bnQtd2l0aG91dC1rbm93bi1wYXNzd29yZA',
       'member', 'active', now() - ((n % 1500) || ' days')::interval, now() - ((n % 1500) || ' days')::interval
FROM generate_series(1, 10300) n;

-- Members. Categories by n: 1-1200 life, 1201-5500 professional, 5501-9000 general,
-- 9001-10000 student. About 5% expired (n % 20 = 0), 1% suspended (n % 100 = 7),
-- 3% hidden from the directory (n % 33 = 0).
CREATE TEMP TABLE sample_member_plan ON COMMIT DROP AS
SELECT n,
       CASE WHEN n <= 1200 THEN 'life' WHEN n <= 5500 THEN 'professional'
            WHEN n <= 9000 THEN 'general' ELSE 'student' END AS code,
       CASE WHEN n <= 1200 THEN 1 ELSE 1 + n % 3 END AS years,
       CASE WHEN n <= 1200 THEN current_date - (200 + n % 2000)
            WHEN n % 20 = 0 THEN (current_date - ((1 + n % 3) * 365 + 30 + n % 200))
            ELSE (current_date - (((n % 3)) * 365 + n % 300)) END AS joined_on
FROM generate_series(1, 10000) n;

INSERT INTO dcab.members (member_no, user_id, category_id, status, display_name, organization_name, designation,
                          profession, city, division, joined_on, valid_until, directory_visible, approved_by_user_id,
                          created_at)
SELECT dcab.next_member_no(extract(year FROM p.joined_on)::integer),
       u.id, c.id,
       CASE WHEN p.code <> 'life' AND p.n % 20 = 0 THEN 'expired' WHEN p.n % 100 = 7 THEN 'suspended' ELSE 'active' END,
       u.full_name,
       'Sample ' || (ARRAY['Tier III Data Hub','Cloud Works','Colo Centre','Network Systems','Power and Cooling',
                           'Edge Computing','Digital Infrastructure','Hosting Services'])[1 + p.n % 8] || ' Ltd',
       (ARRAY['Data Center Engineer','Network Engineer','Facility Manager','Cloud Architect','NOC Lead',
              'Electrical Engineer','Security Analyst','Operations Manager','Student'])[1 + p.n % 9],
       (ARRAY['Engineer','Network engineer','Facility manager','Cloud architect','Consultant',
              'Electrical engineer','Security analyst','Operations manager','Student'])[1 + p.n % 9],
       (ARRAY['Dhaka','Chattogram','Rajshahi','Khulna','Barishal','Sylhet','Rangpur','Mymensingh'])[1 + p.n % 8],
       (ARRAY['dhaka','chattogram','rajshahi','khulna','barishal','sylhet','rangpur','mymensingh'])[1 + p.n % 8],
       p.joined_on,
       CASE WHEN p.code = 'life' THEN NULL ELSE (p.joined_on + make_interval(years => p.years) - interval '1 day')::date END,
       p.n % 33 <> 0,
       (SELECT id FROM dcab.users WHERE email = 'sample.staff.admin1@example.test'),
       p.joined_on::timestamptz
FROM sample_member_plan p
JOIN dcab.users u ON u.email = 'sample.' || p.n || '@example.test'
JOIN dcab.membership_categories c ON c.code = p.code
ORDER BY p.n;

-- One active digital ID card per member (verify code SAMPLE + 16 digits).
INSERT INTO dcab.member_id_cards (member_id, verify_code, issued_at, valid_until, issued_by_user_id)
SELECT m.id, 'SAMPLE' || lpad(split_part(split_part(u.email, '@', 1), '.', 2), 16, '0'),
       m.joined_on::timestamptz, m.valid_until,
       (SELECT id FROM dcab.users WHERE email = 'sample.staff.admin1@example.test')
FROM dcab.members m
JOIN dcab.users u ON u.id = m.user_id
WHERE u.email LIKE 'sample.%@example.test';
