-- DB-03b Membership extensions: periods, upgrades, public views, numbering
-- (specs/db/03b_membership_ext.md). Builds on 0003-0005; tables are empty
-- except the four categories. Applied by db/migrate.sh as dcenter_migrator
-- inside one transaction.

-- 1. number_sequences, dcab.next_number(), dcab.next_application_no() --------
CREATE TABLE dcab.number_sequences (
  id          uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  scope       text NOT NULL
              CONSTRAINT number_sequences_scope_format
              CHECK (scope ~ '^[a-z_]+:[0-9]{4}$' AND scope NOT LIKE 'member:%'),
  last_value  integer NOT NULL DEFAULT 0
              CONSTRAINT number_sequences_last_value_nonneg CHECK (last_value >= 0),
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT number_sequences_scope_key UNIQUE (scope)
);
CREATE TRIGGER number_sequences_set_updated_at BEFORE UPDATE ON dcab.number_sequences
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- Next value for a scope such as application:2026. The row lock serialises
-- concurrent callers; a rolled-back call uses no number.
CREATE FUNCTION dcab.next_number(p_scope text) RETURNS integer
LANGUAGE plpgsql VOLATILE AS $$
DECLARE n integer;
BEGIN
  INSERT INTO dcab.number_sequences AS s (scope, last_value) VALUES (p_scope, 1)
  ON CONFLICT (scope) DO UPDATE SET last_value = s.last_value + 1
  RETURNING s.last_value INTO n;
  RETURN n;
END
$$;

-- APP-<year in Asia/Dhaka>-NNNNN. Not truncated past 99999 (the CHECK then fails loudly).
CREATE FUNCTION dcab.next_application_no() RETURNS text
LANGUAGE plpgsql VOLATILE AS $$
DECLARE y text := to_char(now() AT TIME ZONE 'Asia/Dhaka', 'YYYY'); n text;
BEGIN
  n := dcab.next_number('application:' || y)::text;
  RETURN 'APP-' || y || '-' || lpad(n, greatest(5, char_length(n)), '0');
END
$$;

-- 2. membership_categories: extra columns and starting values ---------------
ALTER TABLE dcab.membership_categories
  ADD COLUMN eligibility_note text NULL
    CONSTRAINT membership_categories_eligibility_note_length CHECK (char_length(eligibility_note) <= 300),
  ADD COLUMN benefits jsonb NOT NULL DEFAULT '[]'::jsonb
    CONSTRAINT membership_categories_benefits_array CHECK (jsonb_typeof(benefits) = 'array'),
  ADD COLUMN has_voting_rights boolean NOT NULL DEFAULT false,
  ADD COLUMN committee_eligible boolean NOT NULL DEFAULT false;

UPDATE dcab.membership_categories SET eligibility_note = description,
  benefits = '["Directory listing", "Digital ID", "Event discounts"]'
  WHERE code = 'student';
UPDATE dcab.membership_categories SET eligibility_note = description,
  benefits = '["Member portal access", "Digital ID after approval", "Event registration", "Listed in directory after admin approval"]'
  WHERE code = 'general';
UPDATE dcab.membership_categories SET eligibility_note = description, committee_eligible = true,
  benefits = '["Everything in Student", "Certificates", "Committee eligibility", "Career network"]'
  WHERE code = 'professional';
UPDATE dcab.membership_categories SET eligibility_note = description, committee_eligible = true,
  has_voting_rights = true,
  benefits = '["One-time payment", "Voting rights", "Priority support", "Lifetime ID"]'
  WHERE code = 'life';

-- 3. membership_applications: numbering, fee, eligibility, new statuses ------
ALTER TABLE dcab.membership_applications
  ADD COLUMN application_no text NOT NULL DEFAULT dcab.next_application_no()
    CONSTRAINT membership_applications_application_no_format CHECK (application_no ~ '^APP-[0-9]{4}-[0-9]{5}$'),
  ADD COLUMN division text NULL
    CONSTRAINT membership_applications_division_valid CHECK (division IN (
      'dhaka', 'chattogram', 'rajshahi', 'khulna', 'barishal', 'sylhet', 'rangpur', 'mymensingh')),
  ADD COLUMN experience_years integer NULL
    CONSTRAINT membership_applications_experience_range CHECK (experience_years BETWEEN 0 AND 70),
  ADD COLUMN education text NULL
    CONSTRAINT membership_applications_education_length CHECK (char_length(education) <= 300),
  ADD COLUMN fee_poisha bigint NOT NULL
    CONSTRAINT membership_applications_fee_nonneg CHECK (fee_poisha >= 0),
  ADD COLUMN eligibility_result text NULL
    CONSTRAINT membership_applications_eligibility_result_valid CHECK (eligibility_result IN ('eligible', 'not_eligible')),
  ADD COLUMN eligibility_checked_at timestamptz NULL,
  ADD COLUMN correction_note text NULL
    CONSTRAINT membership_applications_correction_note_length CHECK (char_length(correction_note) BETWEEN 1 AND 1000),
  ADD CONSTRAINT membership_applications_application_no_key UNIQUE (application_no),
  ADD CONSTRAINT membership_applications_eligibility_consistent
    CHECK ((eligibility_result IS NULL) = (eligibility_checked_at IS NULL)),
  ADD CONSTRAINT membership_applications_eligibility_failed_result
    CHECK (status <> 'eligibility_failed' OR eligibility_result = 'not_eligible'),
  ADD CONSTRAINT membership_applications_correction_has_note
    CHECK (status <> 'correction_requested' OR correction_note IS NOT NULL);

-- New status list (changes_requested becomes correction_requested).
ALTER TABLE dcab.membership_applications
  DROP CONSTRAINT membership_applications_status_valid,
  DROP CONSTRAINT membership_applications_submitted_has_time,
  DROP CONSTRAINT membership_applications_decision_has_note;
ALTER TABLE dcab.membership_applications
  ADD CONSTRAINT membership_applications_status_valid CHECK (status IN (
    'draft', 'submitted', 'correction_requested', 'eligibility_failed', 'payment_pending',
    'under_review', 'approved', 'rejected', 'withdrawn')),
  ADD CONSTRAINT membership_applications_submitted_has_time
    CHECK (status IN ('draft', 'withdrawn') OR submitted_at IS NOT NULL),
  ADD CONSTRAINT membership_applications_decision_has_note
    CHECK (status <> 'rejected' OR decision_note IS NOT NULL);

DROP INDEX dcab.membership_applications_one_open_per_user;
CREATE UNIQUE INDEX membership_applications_one_open_per_user ON dcab.membership_applications (applicant_user_id)
  WHERE status NOT IN ('approved', 'rejected', 'withdrawn');

-- The fee is fixed when the application is created.
CREATE FUNCTION dcab.membership_applications_fill_fee() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.fee_poisha IS NULL THEN
    SELECT c.fee_poisha INTO NEW.fee_poisha FROM dcab.membership_categories c WHERE c.id = NEW.category_id;
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER membership_applications_fill_fee BEFORE INSERT ON dcab.membership_applications
  FOR EACH ROW EXECUTE PROCEDURE dcab.membership_applications_fill_fee();

-- Documents may be removed while the applicant can still edit the application.
CREATE OR REPLACE FUNCTION dcab.application_documents_guard_delete() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM dcab.membership_applications a
                 WHERE a.id = OLD.application_id AND a.status IN ('draft', 'correction_requested')) THEN
    RAISE EXCEPTION 'application_documents is locked' USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN OLD;
END
$$;

-- 4. application_documents: replaced status ---------------------------------
ALTER TABLE dcab.application_documents
  DROP CONSTRAINT application_documents_status_valid,
  DROP CONSTRAINT application_documents_review_has_reviewer;
ALTER TABLE dcab.application_documents
  ADD CONSTRAINT application_documents_status_valid
    CHECK (status IN ('uploaded', 'accepted', 'rejected', 'replaced')),
  ADD CONSTRAINT application_documents_review_has_reviewer
    CHECK (status NOT IN ('accepted', 'rejected') OR (reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL));

-- 5. members: division, bio, statistics indexes ------------------------------
ALTER TABLE dcab.members
  ADD COLUMN division text NULL
    CONSTRAINT members_division_valid CHECK (division IN (
      'dhaka', 'chattogram', 'rajshahi', 'khulna', 'barishal', 'sylhet', 'rangpur', 'mymensingh')),
  ADD COLUMN bio text NULL
    CONSTRAINT members_bio_length CHECK (char_length(bio) <= 1000);
CREATE INDEX members_status_category_idx ON dcab.members (status, category_id);
CREATE INDEX members_division_idx ON dcab.members (division);

-- 6. membership_periods -------------------------------------------------------
CREATE TABLE dcab.membership_periods (
  id            uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  member_id     uuid NOT NULL REFERENCES dcab.members (id) ON DELETE RESTRICT,
  category_id   uuid NOT NULL REFERENCES dcab.membership_categories (id) ON DELETE RESTRICT,
  period_start  date NOT NULL,
  period_end    date NULL,
  fee_poisha    bigint NOT NULL
                CONSTRAINT membership_periods_fee_nonneg CHECK (fee_poisha >= 0),
  source        text NOT NULL
                CONSTRAINT membership_periods_source_valid CHECK (source IN ('application', 'renewal', 'upgrade', 'import')),
  status        text NOT NULL DEFAULT 'pending_payment'
                CONSTRAINT membership_periods_status_valid CHECK (status IN ('pending_payment', 'active', 'cancelled')),
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT membership_periods_member_start_key UNIQUE (member_id, period_start),
  CONSTRAINT membership_periods_end_after_start CHECK (period_end >= period_start)
);
CREATE INDEX membership_periods_category_id_idx ON dcab.membership_periods (category_id);
CREATE TRIGGER membership_periods_set_updated_at BEFORE UPDATE ON dcab.membership_periods
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- period_end is NULL exactly for one_time (lifetime) categories.
CREATE FUNCTION dcab.membership_periods_check_end() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE b text;
BEGIN
  SELECT billing_period INTO b FROM dcab.membership_categories WHERE id = NEW.category_id;
  IF (b = 'one_time') <> (NEW.period_end IS NULL) THEN
    RAISE EXCEPTION 'membership_periods: period_end must be NULL exactly for one_time categories'
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER membership_periods_check_end BEFORE INSERT OR UPDATE ON dcab.membership_periods
  FOR EACH ROW EXECUTE PROCEDURE dcab.membership_periods_check_end();

-- 7. membership_change_requests ---------------------------------------------
CREATE TABLE dcab.membership_change_requests (
  id                uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  member_id         uuid NOT NULL REFERENCES dcab.members (id) ON DELETE RESTRICT,
  from_category_id  uuid NOT NULL REFERENCES dcab.membership_categories (id) ON DELETE RESTRICT,
  to_category_id    uuid NOT NULL REFERENCES dcab.membership_categories (id) ON DELETE RESTRICT,
  status            text NOT NULL DEFAULT 'requested'
                    CONSTRAINT membership_change_requests_status_valid
                    CHECK (status IN ('requested', 'approved', 'rejected', 'cancelled')),
  note              text NULL
                    CONSTRAINT membership_change_requests_note_length CHECK (char_length(note) <= 500),
  decided_by        uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  decided_at        timestamptz NULL,
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT membership_change_requests_different_category CHECK (from_category_id <> to_category_id),
  CONSTRAINT membership_change_requests_decision_has_decider
    CHECK (status NOT IN ('approved', 'rejected') OR (decided_by IS NOT NULL AND decided_at IS NOT NULL))
);
CREATE INDEX membership_change_requests_member_id_idx ON dcab.membership_change_requests (member_id);
CREATE INDEX membership_change_requests_from_category_id_idx ON dcab.membership_change_requests (from_category_id);
CREATE INDEX membership_change_requests_to_category_id_idx ON dcab.membership_change_requests (to_category_id);
CREATE INDEX membership_change_requests_decided_by_idx ON dcab.membership_change_requests (decided_by);
CREATE UNIQUE INDEX membership_change_requests_one_open_per_member ON dcab.membership_change_requests (member_id)
  WHERE status = 'requested';
CREATE TRIGGER membership_change_requests_set_updated_at BEFORE UPDATE ON dcab.membership_change_requests
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 8. Public views: the only shapes public pages read --------------------------
CREATE VIEW dcab.member_directory_v AS
  SELECT m.id, m.display_name AS full_name, m.profession, m.organization_name AS organization,
         m.designation, m.city, m.division, c.name AS category_name, m.photo_storage_key
  FROM dcab.members m
  JOIN dcab.membership_categories c ON c.id = m.category_id
  WHERE m.status = 'active' AND m.directory_visible;

CREATE VIEW dcab.member_verification_v AS
  SELECT k.verify_code, m.member_no, m.display_name AS full_name, c.name AS category_name,
         m.status, m.valid_until,
         (k.status = 'active' AND m.status = 'active'
          AND (m.valid_until IS NULL OR m.valid_until >= (now() AT TIME ZONE 'Asia/Dhaka')::date)) AS is_valid
  FROM dcab.member_id_cards k
  JOIN dcab.members m ON m.id = k.member_id
  JOIN dcab.membership_categories c ON c.id = m.category_id;

-- Grants (default privileges give dcenter_app SELECT, INSERT, UPDATE; no DELETE here)
REVOKE ALL ON FUNCTION dcab.next_number(text) FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.next_application_no() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.membership_applications_fill_fee() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.membership_periods_check_end() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION dcab.next_number(text) TO dcenter_app;
GRANT EXECUTE ON FUNCTION dcab.next_application_no() TO dcenter_app;
