-- DB-04 Committees and leadership (specs/db/04_committees_leadership.md).
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

-- Website serial order of positions.
CREATE FUNCTION dcab.committee_position_rank(p_position text) RETURNS integer
LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE p_position
    WHEN 'founder_president' THEN 1  WHEN 'sr_vice_president' THEN 2
    WHEN 'vice_president'    THEN 3  WHEN 'director'          THEN 4
    WHEN 'adviser'           THEN 5  WHEN 'general_secretary' THEN 6
    WHEN 'joint_secretary'   THEN 7  WHEN 'treasurer'         THEN 8
    WHEN 'executive_member'  THEN 9  WHEN 'founding_member'   THEN 10
    WHEN 'convener'          THEN 11 WHEN 'member'            THEN 12
  END
$$;

-- 1. committees ----------------------------------------------------------------
CREATE TABLE dcab.committees (
  id             uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  slug           text NOT NULL CONSTRAINT committees_slug_format CHECK (slug ~ '^[a-z0-9-]{3,80}$'),
  name           text NOT NULL CONSTRAINT committees_name_length CHECK (char_length(name) BETWEEN 3 AND 160),
  kind           text NOT NULL CONSTRAINT committees_kind_valid CHECK (kind IN ('central', 'sub', 'divisional')),
  division       text NULL CONSTRAINT committees_division_valid CHECK (division IN (
                   'dhaka', 'chattogram', 'rajshahi', 'khulna', 'barishal', 'sylhet', 'rangpur', 'mymensingh')),
  description    text NULL CONSTRAINT committees_description_length CHECK (char_length(description) <= 2000),
  term_start     date NULL,
  term_end       date NULL,
  is_active      boolean NOT NULL DEFAULT true,
  display_order  integer NOT NULL DEFAULT 0,
  created_by     uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  updated_by     uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT committees_slug_key UNIQUE (slug),
  CONSTRAINT committees_term_order CHECK (term_end >= term_start),
  CONSTRAINT committees_division_matches_kind CHECK ((kind = 'divisional') = (division IS NOT NULL))
);
CREATE INDEX committees_created_by_idx ON dcab.committees (created_by);
CREATE INDEX committees_updated_by_idx ON dcab.committees (updated_by);
CREATE UNIQUE INDEX committees_one_active_central ON dcab.committees (kind)
  WHERE kind = 'central' AND is_active;
CREATE TRIGGER committees_set_updated_at BEFORE UPDATE ON dcab.committees
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 2. committee_members --------------------------------------------------------
CREATE TABLE dcab.committee_members (
  id                 uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  committee_id       uuid NOT NULL REFERENCES dcab.committees (id) ON DELETE RESTRICT,
  member_id          uuid NULL REFERENCES dcab.members (id) ON DELETE RESTRICT,
  full_name          text NOT NULL CONSTRAINT committee_members_full_name_length CHECK (char_length(full_name) BETWEEN 2 AND 120),
  position           text NOT NULL CONSTRAINT committee_members_position_valid CHECK (position IN (
                       'founder_president', 'sr_vice_president', 'vice_president', 'director', 'adviser',
                       'general_secretary', 'joint_secretary', 'treasurer', 'executive_member',
                       'founding_member', 'convener', 'member')),
  position_order     integer NOT NULL DEFAULT 0,
  designation        text NULL CONSTRAINT committee_members_designation_length CHECK (char_length(designation) <= 160),
  bio                text NULL CONSTRAINT committee_members_bio_length CHECK (char_length(bio) <= 2000),
  photo_storage_key  text NULL CONSTRAINT committee_members_photo_storage_key_format
                     CHECK (photo_storage_key ~ '^[a-z0-9][a-z0-9/_.-]*$' AND char_length(photo_storage_key) <= 300
                            AND strpos(photo_storage_key, '..') = 0),
  public_email       text NULL CONSTRAINT committee_members_public_email_format CHECK (public_email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
  public_phone       text NULL CONSTRAINT committee_members_public_phone_format CHECK (public_phone ~ '^\+8801[3-9][0-9]{8}$'),
  status             text NOT NULL DEFAULT 'active' CONSTRAINT committee_members_status_valid CHECK (status IN ('active', 'former')),
  joined_on          date NULL,
  left_on            date NULL,
  created_by         uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  updated_by         uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at         timestamptz NOT NULL DEFAULT now(),
  updated_at         timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT committee_members_left_after_joined CHECK (left_on >= joined_on),
  CONSTRAINT committee_members_former_has_left_on CHECK ((status = 'former') = (left_on IS NOT NULL))
);
CREATE INDEX committee_members_committee_idx ON dcab.committee_members (committee_id, status, position_order);
CREATE INDEX committee_members_member_id_idx ON dcab.committee_members (member_id);
CREATE INDEX committee_members_created_by_idx ON dcab.committee_members (created_by);
CREATE INDEX committee_members_updated_by_idx ON dcab.committee_members (updated_by);
CREATE TRIGGER committee_members_set_updated_at BEFORE UPDATE ON dcab.committee_members
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 3. Public view ---------------------------------------------------------------
CREATE VIEW dcab.committee_public_v AS
  SELECT c.slug AS committee_slug, c.name AS committee_name, c.kind AS committee_kind, c.division,
         c.display_order AS committee_order,
         p.id AS person_id, p.full_name, p.position,
         CASE p.position
           WHEN 'founder_president' THEN 'Founder & President' WHEN 'sr_vice_president' THEN 'Sr. Vice President'
           WHEN 'vice_president' THEN 'Vice President'          WHEN 'director' THEN 'Director'
           WHEN 'adviser' THEN 'Advisers'                       WHEN 'general_secretary' THEN 'General Secretary'
           WHEN 'joint_secretary' THEN 'Joint Secretary'        WHEN 'treasurer' THEN 'Treasurer'
           WHEN 'executive_member' THEN 'Executive Member'      WHEN 'founding_member' THEN 'Founding Members'
           WHEN 'convener' THEN 'Convener'                      WHEN 'member' THEN 'Member'
         END AS position_label,
         dcab.committee_position_rank(p.position) AS position_rank, p.position_order,
         p.designation, p.bio, p.photo_storage_key, p.public_email, p.public_phone
  FROM dcab.committee_members p
  JOIN dcab.committees c ON c.id = p.committee_id
  WHERE c.is_active AND p.status = 'active';

-- Guards (CLAUDE.md, specs/db/03c_owner_guards.md) and grants ------------------
CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab.committees
  FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only();
CREATE TRIGGER _guard_owner_only BEFORE DELETE ON dcab.committees
  FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only();
CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab.committee_members
  FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only();
CREATE TRIGGER _guard_owner_only BEFORE DELETE ON dcab.committee_members
  FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only();

REVOKE ALL ON FUNCTION dcab.committee_position_rank(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION dcab.committee_position_rank(text) TO dcenter_app;
