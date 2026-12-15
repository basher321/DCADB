-- DB-23 Committee position: Head of Regulatory and Compliance (specs/db/23_head_regulatory_compliance.md).
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

ALTER TABLE dcab.committee_members DROP CONSTRAINT committee_members_position_valid;
ALTER TABLE dcab.committee_members ADD CONSTRAINT committee_members_position_valid CHECK (position IN (
  'founder_president', 'sr_vice_president', 'vice_president', 'vice_president_general_secretary',
  'director', 'head_regulatory_compliance', 'adviser', 'general_secretary', 'joint_secretary', 'treasurer',
  'executive_member', 'founding_member', 'digital_marketing', 'lifetime_general_member', 'convener',
  'member')) NOT VALID;
ALTER TABLE dcab.committee_members VALIDATE CONSTRAINT committee_members_position_valid;

CREATE OR REPLACE FUNCTION dcab.committee_position_rank(p_position text) RETURNS integer
LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE p_position
    WHEN 'founder_president' THEN 1  WHEN 'sr_vice_president' THEN 2
    WHEN 'vice_president'    THEN 3  WHEN 'vice_president_general_secretary' THEN 4
    WHEN 'director'          THEN 5  WHEN 'head_regulatory_compliance' THEN 6
    WHEN 'adviser'           THEN 7
    WHEN 'general_secretary' THEN 8  WHEN 'joint_secretary'   THEN 9
    WHEN 'treasurer'         THEN 10 WHEN 'executive_member'  THEN 11
    WHEN 'founding_member'   THEN 12 WHEN 'digital_marketing' THEN 13
    WHEN 'lifetime_general_member' THEN 14
    WHEN 'convener'          THEN 15 WHEN 'member'            THEN 16
  END
$$;

CREATE OR REPLACE VIEW dcab.committee_public_v AS
  SELECT c.slug AS committee_slug, c.name AS committee_name, c.kind AS committee_kind, c.division,
         c.display_order AS committee_order,
         p.id AS person_id, p.full_name, p.position,
         CASE p.position
           WHEN 'founder_president' THEN 'Founder & President' WHEN 'sr_vice_president' THEN 'Sr. Vice President'
           WHEN 'vice_president' THEN 'Vice President'
           WHEN 'vice_president_general_secretary' THEN 'Vice President & General Secretary'
           WHEN 'director' THEN 'Director'
           WHEN 'head_regulatory_compliance' THEN 'Head of Regulatory and Compliance'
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
