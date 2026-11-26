-- DB-09 sample data 04: the active central committee (every position in serial order),
-- 3 sub-committees, 8 divisional committees and one dissolved older central committee.
-- People are sample members. Staging only. INSERT-only.

SELECT setseed(0.42);

INSERT INTO dcab.committees (slug, name, kind, division, description, term_start, term_end, is_active, display_order)
VALUES ('sample-central-2025', 'Sample Central Executive Committee 2025-2027', 'central', NULL,
        'Sample data: the current central committee.', '2025-01-01', '2027-12-31', true, 1),
       ('sample-central-2022', 'Sample Central Executive Committee 2022-2024', 'central', NULL,
        'Sample data: the previous central committee.', '2022-01-01', '2024-12-31', false, 90),
       ('sample-sub-standards', 'Sample Standards and Certification Sub-committee', 'sub', NULL, NULL, '2025-01-01', NULL, true, 10),
       ('sample-sub-events', 'Sample Events and Training Sub-committee', 'sub', NULL, NULL, '2025-01-01', NULL, true, 11),
       ('sample-sub-policy', 'Sample Policy and Advocacy Sub-committee', 'sub', NULL, NULL, '2025-01-01', NULL, true, 12);

INSERT INTO dcab.committees (slug, name, kind, division, term_start, is_active, display_order)
SELECT 'sample-division-' || d, 'Sample ' || initcap(d) || ' Divisional Committee', 'divisional', d, '2025-01-01', true,
       20 + row_number() OVER ()
FROM unnest(ARRAY['dhaka','chattogram','rajshahi','khulna','barishal','sylhet','rangpur','mymensingh']) d;

-- Central committee: positions in serial order; people are life members 1..23.
INSERT INTO dcab.committee_members (committee_id, member_id, full_name, position, position_order, designation, bio,
                                    photo_storage_key, joined_on)
SELECT c.id, m.id, m.display_name, p.position, p.ord, m.designation || ', ' || m.organization_name,
       'Sample biography for the leadership page.',
       'sample-photos/leaders/' || p.seq || '.jpg', '2025-01-01'
FROM (SELECT row_number() OVER () AS seq, position, ord FROM (VALUES
        ('founder_president', 1), ('sr_vice_president', 1), ('vice_president', 1),
        ('director', 1), ('director', 2), ('adviser', 1), ('adviser', 2), ('adviser', 3),
        ('general_secretary', 1), ('joint_secretary', 1), ('treasurer', 1),
        ('executive_member', 1), ('executive_member', 2), ('executive_member', 3), ('executive_member', 4),
        ('founding_member', 1), ('founding_member', 2), ('founding_member', 3), ('founding_member', 4),
        ('founding_member', 5), ('founding_member', 6), ('founding_member', 7), ('founding_member', 8)) v (position, ord)) p
JOIN dcab.users u ON u.email = 'sample.' || p.seq || '@example.test'
JOIN dcab.members m ON m.user_id = u.id
JOIN dcab.committees c ON c.slug = 'sample-central-2025';

-- The dissolved older committee keeps its people as history.
INSERT INTO dcab.committee_members (committee_id, member_id, full_name, position, position_order, joined_on)
SELECT c.id, m.id, m.display_name, (ARRAY['founder_president','general_secretary','treasurer','director','director'])[g], g,
       '2022-01-01'
FROM generate_series(1, 5) g
JOIN dcab.users u ON u.email = 'sample.' || (100 + g) || '@example.test'
JOIN dcab.members m ON m.user_id = u.id
JOIN dcab.committees c ON c.slug = 'sample-central-2022';

-- Sub-committees and divisional committees: a convener and six members each.
INSERT INTO dcab.committee_members (committee_id, member_id, full_name, position, position_order, joined_on)
SELECT c.id, m.id, m.display_name, CASE WHEN g = 1 THEN 'convener' ELSE 'member' END, g, '2025-01-01'
FROM (SELECT id, row_number() OVER (ORDER BY slug) AS k FROM dcab.committees
      WHERE slug LIKE 'sample-sub-%' OR slug LIKE 'sample-division-%') c
CROSS JOIN generate_series(1, 7) g
JOIN dcab.users u ON u.email = 'sample.' || (200 + c.k * 10 + g) || '@example.test'
JOIN dcab.members m ON m.user_id = u.id;
