-- DB-24 Committee position label: Regulatory and Compliance (specs/db/24_regulatory_compliance_label.md).
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

CREATE OR REPLACE VIEW dcab.committee_public_v AS
  SELECT c.slug AS committee_slug, c.name AS committee_name, c.kind AS committee_kind, c.division,
         c.display_order AS committee_order,
         p.id AS person_id, p.full_name, p.position,
         CASE p.position
           WHEN 'founder_president' THEN 'Founder & President' WHEN 'sr_vice_president' THEN 'Sr. Vice President'
           WHEN 'vice_president' THEN 'Vice President'
           WHEN 'vice_president_general_secretary' THEN 'Vice President & General Secretary'
           WHEN 'director' THEN 'Director'
           WHEN 'head_regulatory_compliance' THEN 'Regulatory and Compliance'
           WHEN 'adviser' THEN 'Advisor'                        WHEN 'general_secretary' THEN 'General Secretary'
           WHEN 'joint_secretary' THEN 'Joint Secretary'        WHEN 'treasurer' THEN 'Treasurer'
           WHEN 'executive_member' THEN 'Executive Member'      WHEN 'founding_member' THEN 'Founding Members'
           WHEN 'digital_marketing' THEN 'Digital Marketing'
           WHEN 'lifetime_general_member' THEN 'Lifetime General Member'
           WHEN 'convener' THEN 'Convener'                      WHEN 'member' THEN 'Member'
         END AS position_label,
         dcab.committee_position_rank(p.position) AS position_rank, p.position_order,
         p.designation, p.bio, p.photo_storage_key, p.public_email, p.public_phone
  FROM dcab.committee_members p
  JOIN dcab.committees c ON c.id = p.committee_id
  WHERE c.is_active AND p.status = 'active';
