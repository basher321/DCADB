-- DB-15 Committee positions: Lifetime General Member, Advisor label; bitpfc founder
-- (specs/db/15_committee_positions.md). Applied by db/migrate.sh as dcenter_migrator inside one transaction.

ALTER TABLE dcab.committee_members DROP CONSTRAINT committee_members_position_valid;
ALTER TABLE dcab.committee_members ADD CONSTRAINT committee_members_position_valid CHECK (position IN (
  'founder_president', 'sr_vice_president', 'vice_president', 'director', 'adviser',
  'general_secretary', 'joint_secretary', 'treasurer', 'executive_member',
  'founding_member', 'lifetime_general_member', 'convener', 'member')) NOT VALID;
ALTER TABLE dcab.committee_members VALIDATE CONSTRAINT committee_members_position_valid;

CREATE OR REPLACE FUNCTION dcab.committee_position_rank(p_position text) RETURNS integer
LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE p_position
    WHEN 'founder_president' THEN 1  WHEN 'sr_vice_president' THEN 2
    WHEN 'vice_president'    THEN 3  WHEN 'director'          THEN 4
    WHEN 'adviser'           THEN 5  WHEN 'general_secretary' THEN 6
    WHEN 'joint_secretary'   THEN 7  WHEN 'treasurer'         THEN 8
    WHEN 'executive_member'  THEN 9  WHEN 'founding_member'   THEN 10
    WHEN 'lifetime_general_member' THEN 11
    WHEN 'convener'          THEN 12 WHEN 'member'            THEN 13
  END
$$;

CREATE OR REPLACE VIEW dcab.committee_public_v AS
  SELECT c.slug AS committee_slug, c.name AS committee_name, c.kind AS committee_kind, c.division,
         c.display_order AS committee_order,
         p.id AS person_id, p.full_name, p.position,
         CASE p.position
           WHEN 'founder_president' THEN 'Founder & President' WHEN 'sr_vice_president' THEN 'Sr. Vice President'
           WHEN 'vice_president' THEN 'Vice President'          WHEN 'director' THEN 'Director'
           WHEN 'adviser' THEN 'Advisor'                        WHEN 'general_secretary' THEN 'General Secretary'
           WHEN 'joint_secretary' THEN 'Joint Secretary'        WHEN 'treasurer' THEN 'Treasurer'
           WHEN 'executive_member' THEN 'Executive Member'      WHEN 'founding_member' THEN 'Founding Members'
           WHEN 'lifetime_general_member' THEN 'Lifetime General Member'
           WHEN 'convener' THEN 'Convener'                      WHEN 'member' THEN 'Member'
         END AS position_label,
         dcab.committee_position_rank(p.position) AS position_rank, p.position_order,
         p.designation, p.bio, p.photo_storage_key, p.public_email, p.public_phone
  FROM dcab.committee_members p
  JOIN dcab.committees c ON c.id = p.committee_id
  WHERE c.is_active AND p.status = 'active';

UPDATE dcab.partner_organizations o
SET facts = (SELECT jsonb_agg(CASE WHEN f ->> 'value' = 'Saleh Mobin (as reported in 2023)'
                                   THEN '{"label": "Founder & President", "value": "Md. Feroz Alam"}'::jsonb
                                   ELSE f END ORDER BY i)
             FROM jsonb_array_elements(o.facts) WITH ORDINALITY AS e (f, i))
WHERE o.slug = 'bitpfc'
  AND o.facts @> '[{"value": "Saleh Mobin (as reported in 2023)"}]'::jsonb;
