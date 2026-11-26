-- DB-09 sample data 02: one approved application per sample member (10,000), 300 open
-- applications (50 in each open status) for the applicant users, and 25,000 documents.
-- Staging only. INSERT-only, plus one UPDATE ... WHERE that links members to their
-- approved application.

SELECT setseed(0.42);

-- Approved applications, submitted 5 days and reviewed 1 day before joining.
INSERT INTO dcab.membership_applications (applicant_user_id, category_id, status, full_name, organization_name,
  designation, profession, city, division, phone, experience_years, education, submitted_at, eligibility_result,
  eligibility_checked_at, reviewed_by_user_id, reviewed_at, created_at)
SELECT m.user_id, m.category_id, 'approved', m.display_name, m.organization_name, m.designation, m.profession,
       m.city, m.division, u.phone, 1 + (abs(hashtext(u.email)) % 25),
       (ARRAY['BSc in CSE','BSc in EEE','MSc in Networking','Diploma in Engineering','BBA'])[1 + abs(hashtext(u.email)) % 5],
       m.joined_on - 5, 'eligible', m.joined_on - 3,
       (SELECT id FROM dcab.users WHERE email = 'sample.staff.admin1@example.test'),
       m.joined_on - 1, m.joined_on - 6
FROM dcab.members m
JOIN dcab.users u ON u.id = m.user_id
WHERE u.email LIKE 'sample.%@example.test';

UPDATE dcab.members m SET application_id = a.id
FROM dcab.membership_applications a, dcab.users u
WHERE a.applicant_user_id = m.user_id AND a.status = 'approved' AND u.id = m.user_id
  AND u.email LIKE 'sample.%@example.test' AND m.application_id IS NULL;

-- 300 open applications: 50 in each open status.
INSERT INTO dcab.membership_applications (applicant_user_id, category_id, status, full_name, city, division, phone,
  submitted_at, eligibility_result, eligibility_checked_at, correction_note, created_at)
SELECT u.id, c.id, s.status, u.full_name,
       (ARRAY['Dhaka','Chattogram','Rajshahi','Khulna','Barishal','Sylhet','Rangpur','Mymensingh'])[1 + n % 8],
       (ARRAY['dhaka','chattogram','rajshahi','khulna','barishal','sylhet','rangpur','mymensingh'])[1 + n % 8],
       u.phone,
       CASE WHEN s.status = 'draft' THEN NULL ELSE now() - ((n % 20) || ' days')::interval END,
       CASE WHEN s.status = 'eligibility_failed' THEN 'not_eligible'
            WHEN s.status IN ('payment_pending', 'under_review') THEN 'eligible' END,
       CASE WHEN s.status IN ('eligibility_failed', 'payment_pending', 'under_review')
            THEN now() - ((n % 20) || ' days')::interval + interval '1 day' END,
       CASE WHEN s.status = 'correction_requested' THEN 'Please upload a clearer copy of your national ID.' END,
       now() - ((n % 20 + 1) || ' days')::interval
FROM generate_series(10001, 10300) n
JOIN dcab.users u ON u.email = 'sample.' || n || '@example.test'
JOIN dcab.membership_categories c
  ON c.code = (ARRAY['student','general','professional','life'])[1 + n % 4]
CROSS JOIN LATERAL (SELECT (ARRAY['draft','submitted','correction_requested','eligibility_failed',
                                  'payment_pending','under_review'])[1 + n % 6] AS status) s;

-- Documents: photo and national ID for every approved application (20,000), employment
-- proof for professional members 1201-5500 (4,300) and life members 1-700 (700).
INSERT INTO dcab.application_documents (application_id, kind, storage_key, original_filename, content_type,
  size_bytes, sha256, status, uploaded_by_user_id, reviewed_by_user_id, reviewed_at, created_at)
SELECT a.id, d.kind,
       'sample-docs/' || split_part(split_part(u.email, '@', 1), '.', 2) || '/' || d.kind || d.ext,
       d.kind || d.ext, d.ctype, 100000 + abs(hashtext(u.email || d.kind)) % 4000000,
       md5(u.email || d.kind) || md5(d.kind || u.email),
       'accepted', a.applicant_user_id,
       (SELECT id FROM dcab.users WHERE email = 'sample.staff.admin1@example.test'),
       a.reviewed_at, a.submitted_at
FROM dcab.membership_applications a
JOIN dcab.users u ON u.id = a.applicant_user_id
CROSS JOIN LATERAL (
  SELECT * FROM (VALUES ('photo', '.jpg', 'image/jpeg'), ('national_id', '.pdf', 'application/pdf'),
                        ('employment_proof', '.pdf', 'application/pdf')) v (kind, ext, ctype)
  WHERE v.kind <> 'employment_proof'
     OR split_part(split_part(u.email, '@', 1), '.', 2)::integer BETWEEN 1201 AND 5500
     OR split_part(split_part(u.email, '@', 1), '.', 2)::integer BETWEEN 1 AND 700) d
WHERE a.status = 'approved' AND u.email LIKE 'sample.%@example.test';
