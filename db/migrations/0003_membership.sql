-- DB-03 Membership: categories, applications, documents, members, IDs
-- (specs/db/03_membership.md). Additive only.
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

-- 1. membership_categories: Types and fees -----------------------------------
CREATE TABLE dcab.membership_categories (
  id                       uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  code                     text NOT NULL
                           CONSTRAINT membership_categories_code_format CHECK (code ~ '^[a-z][a-z_]{1,39}$'),
  name                     text NOT NULL
                           CONSTRAINT membership_categories_name_length CHECK (char_length(name) BETWEEN 2 AND 80),
  description              text NULL
                           CONSTRAINT membership_categories_description_length CHECK (char_length(description) <= 1000),
  applicant_type           text NOT NULL DEFAULT 'individual'
                           CONSTRAINT membership_categories_applicant_type_valid CHECK (applicant_type IN ('individual', 'organization')),
  fee_poisha               bigint NOT NULL
                           CONSTRAINT membership_categories_fee_nonneg CHECK (fee_poisha >= 0),
  billing_period           text NOT NULL
                           CONSTRAINT membership_categories_billing_period_valid CHECK (billing_period IN ('annual', 'one_time')),
  validity_months          integer NULL
                           CONSTRAINT membership_categories_validity_range CHECK (validity_months BETWEEN 1 AND 120),
  required_document_kinds  text[] NOT NULL DEFAULT '{}'
                           CONSTRAINT membership_categories_document_kinds_valid CHECK (required_document_kinds <@ ARRAY[
                             'photo', 'national_id', 'passport', 'student_id', 'employment_proof',
                             'academic_certificate', 'trade_license', 'recommendation_letter', 'other']::text[]),
  is_active                boolean NOT NULL DEFAULT true,
  sort_order               integer NOT NULL DEFAULT 0,
  created_at               timestamptz NOT NULL DEFAULT now(),
  updated_at               timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT membership_categories_code_key UNIQUE (code),
  CONSTRAINT membership_categories_name_key UNIQUE (name),
  CONSTRAINT membership_categories_validity_matches_billing
    CHECK ((billing_period = 'one_time') = (validity_months IS NULL))
);
CREATE TRIGGER membership_categories_set_updated_at BEFORE UPDATE ON dcab.membership_categories
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

INSERT INTO dcab.membership_categories
  (code, name, description, fee_poisha, billing_period, validity_months, required_document_kinds, sort_order)
VALUES
  ('student', 'Student', 'Currently enrolled', 50000, 'annual', 12,
   ARRAY['photo', 'national_id', 'student_id'], 1),
  ('professional', 'Professional', 'Practising or graduate', 200000, 'annual', 12,
   ARRAY['photo', 'national_id', 'employment_proof'], 2),
  ('life', 'Life member', '10+ years of service', 2500000, 'one_time', NULL,
   ARRAY['photo', 'national_id', 'employment_proof'], 3),
  ('general', 'General / Associate', 'Open to all interested professionals', 100000, 'annual', 12,
   ARRAY['photo', 'national_id'], 4);

-- 2. membership_applications: Apply wizard -> admin review --------------------
CREATE TABLE dcab.membership_applications (
  id                   uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  applicant_user_id    uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  category_id          uuid NOT NULL REFERENCES dcab.membership_categories (id) ON DELETE RESTRICT,
  status               text NOT NULL DEFAULT 'draft'
                       CONSTRAINT membership_applications_status_valid CHECK (status IN (
                         'draft', 'submitted', 'under_review', 'changes_requested',
                         'approved', 'rejected', 'withdrawn')),
  full_name            text NOT NULL
                       CONSTRAINT membership_applications_full_name_length CHECK (char_length(full_name) BETWEEN 2 AND 120),
  organization_name    text NULL
                       CONSTRAINT membership_applications_organization_name_length CHECK (char_length(organization_name) BETWEEN 2 AND 200),
  designation          text NULL
                       CONSTRAINT membership_applications_designation_length CHECK (char_length(designation) <= 120),
  profession           text NULL
                       CONSTRAINT membership_applications_profession_length CHECK (char_length(profession) <= 120),
  city                 text NULL
                       CONSTRAINT membership_applications_city_length CHECK (char_length(city) <= 80),
  phone                text NULL
                       CONSTRAINT membership_applications_phone_format CHECK (phone ~ '^\+8801[3-9][0-9]{8}$'),
  form_data            jsonb NOT NULL DEFAULT '{}'::jsonb
                       CONSTRAINT membership_applications_form_data_object CHECK (jsonb_typeof(form_data) = 'object'),
  submitted_at         timestamptz NULL,
  reviewed_by_user_id  uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  reviewed_at          timestamptz NULL,
  decision_note        text NULL
                       CONSTRAINT membership_applications_decision_note_length CHECK (char_length(decision_note) BETWEEN 1 AND 1000),
  created_at           timestamptz NOT NULL DEFAULT now(),
  updated_at           timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT membership_applications_draft_not_submitted
    CHECK (status <> 'draft' OR submitted_at IS NULL),
  CONSTRAINT membership_applications_submitted_has_time
    CHECK (status NOT IN ('submitted', 'under_review', 'changes_requested', 'approved', 'rejected')
           OR submitted_at IS NOT NULL),
  CONSTRAINT membership_applications_decision_has_reviewer
    CHECK (status NOT IN ('approved', 'rejected')
           OR (reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL)),
  CONSTRAINT membership_applications_decision_has_note
    CHECK (status NOT IN ('rejected', 'changes_requested') OR decision_note IS NOT NULL)
);
CREATE INDEX membership_applications_applicant_user_id_idx ON dcab.membership_applications (applicant_user_id);
CREATE INDEX membership_applications_category_id_idx ON dcab.membership_applications (category_id);
CREATE INDEX membership_applications_reviewed_by_user_id_idx ON dcab.membership_applications (reviewed_by_user_id);
CREATE INDEX membership_applications_status_submitted_at_idx ON dcab.membership_applications (status, submitted_at);
-- One open application per person.
CREATE UNIQUE INDEX membership_applications_one_open_per_user ON dcab.membership_applications (applicant_user_id)
  WHERE status IN ('draft', 'submitted', 'under_review', 'changes_requested');
CREATE TRIGGER membership_applications_set_updated_at BEFORE UPDATE ON dcab.membership_applications
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 3. application_documents: files uploaded with an application ----------------
CREATE TABLE dcab.application_documents (
  id                   uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  application_id       uuid NOT NULL REFERENCES dcab.membership_applications (id) ON DELETE RESTRICT,
  kind                 text NOT NULL
                       CONSTRAINT application_documents_kind_valid CHECK (kind IN (
                         'photo', 'national_id', 'passport', 'student_id', 'employment_proof',
                         'academic_certificate', 'trade_license', 'recommendation_letter', 'other')),
  storage_key          text NOT NULL
                       CONSTRAINT application_documents_storage_key_format
                       CHECK (storage_key ~ '^[a-z0-9][a-z0-9/_.-]{0,299}$' AND strpos(storage_key, '..') = 0),
  original_filename    text NOT NULL
                       CONSTRAINT application_documents_original_filename_length CHECK (char_length(original_filename) BETWEEN 1 AND 255),
  content_type         text NOT NULL
                       CONSTRAINT application_documents_content_type_valid CHECK (content_type IN ('application/pdf', 'image/jpeg', 'image/png')),
  size_bytes           integer NOT NULL
                       CONSTRAINT application_documents_size_range CHECK (size_bytes BETWEEN 1 AND 5242880),
  sha256               text NOT NULL
                       CONSTRAINT application_documents_sha256_hex CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  status               text NOT NULL DEFAULT 'uploaded'
                       CONSTRAINT application_documents_status_valid CHECK (status IN ('uploaded', 'accepted', 'rejected')),
  uploaded_by_user_id  uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  reviewed_by_user_id  uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  reviewed_at          timestamptz NULL,
  review_note          text NULL
                       CONSTRAINT application_documents_review_note_length CHECK (char_length(review_note) BETWEEN 1 AND 500),
  created_at           timestamptz NOT NULL DEFAULT now(),
  updated_at           timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT application_documents_storage_key_key UNIQUE (storage_key),
  CONSTRAINT application_documents_review_has_reviewer
    CHECK (status = 'uploaded' OR (reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL)),
  CONSTRAINT application_documents_rejected_has_note
    CHECK (status <> 'rejected' OR review_note IS NOT NULL)
);
CREATE INDEX application_documents_application_id_idx ON dcab.application_documents (application_id);
CREATE INDEX application_documents_uploaded_by_user_id_idx ON dcab.application_documents (uploaded_by_user_id);
CREATE INDEX application_documents_reviewed_by_user_id_idx ON dcab.application_documents (reviewed_by_user_id);
CREATE TRIGGER application_documents_set_updated_at BEFORE UPDATE ON dcab.application_documents
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- Documents can be removed only while the applicant can still edit the application.
CREATE FUNCTION dcab.application_documents_guard_delete() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM dcab.membership_applications a
                 WHERE a.id = OLD.application_id AND a.status IN ('draft', 'changes_requested')) THEN
    RAISE EXCEPTION 'application_documents is locked' USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN OLD;
END
$$;
CREATE TRIGGER application_documents_guard_delete BEFORE DELETE ON dcab.application_documents
  FOR EACH ROW EXECUTE PROCEDURE dcab.application_documents_guard_delete();

-- 4. members: approved members ----------------------------------------------
CREATE TABLE dcab.members (
  id                   uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  member_no            text NOT NULL
                       CONSTRAINT members_member_no_format CHECK (member_no ~ '^DCAB-[0-9]{4}-[0-9]{4,}$'),
  user_id              uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  category_id          uuid NOT NULL REFERENCES dcab.membership_categories (id) ON DELETE RESTRICT,
  application_id       uuid NULL REFERENCES dcab.membership_applications (id) ON DELETE RESTRICT,
  status               text NOT NULL DEFAULT 'active'
                       CONSTRAINT members_status_valid CHECK (status IN ('active', 'expired', 'suspended', 'terminated')),
  display_name         text NOT NULL
                       CONSTRAINT members_display_name_length CHECK (char_length(display_name) BETWEEN 2 AND 120),
  organization_name    text NULL
                       CONSTRAINT members_organization_name_length CHECK (char_length(organization_name) BETWEEN 2 AND 200),
  designation          text NULL
                       CONSTRAINT members_designation_length CHECK (char_length(designation) <= 120),
  profession           text NULL
                       CONSTRAINT members_profession_length CHECK (char_length(profession) <= 120),
  city                 text NULL
                       CONSTRAINT members_city_length CHECK (char_length(city) <= 80),
  photo_storage_key    text NULL
                       CONSTRAINT members_photo_storage_key_format
                       CHECK (photo_storage_key ~ '^[a-z0-9][a-z0-9/_.-]{0,299}$' AND strpos(photo_storage_key, '..') = 0),
  joined_on            date NOT NULL DEFAULT current_date,
  valid_until          date NULL,
  directory_visible    boolean NOT NULL DEFAULT false,
  approved_by_user_id  uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  status_note          text NULL
                       CONSTRAINT members_status_note_length CHECK (char_length(status_note) BETWEEN 1 AND 500),
  terminated_at        timestamptz NULL,
  created_at           timestamptz NOT NULL DEFAULT now(),
  updated_at           timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT members_member_no_key UNIQUE (member_no),
  CONSTRAINT members_user_id_key UNIQUE (user_id),
  CONSTRAINT members_application_id_key UNIQUE (application_id),
  CONSTRAINT members_valid_after_joined CHECK (valid_until >= joined_on),
  CONSTRAINT members_terminated_consistent CHECK ((status = 'terminated') = (terminated_at IS NOT NULL))
);
CREATE INDEX members_category_id_idx ON dcab.members (category_id);
CREATE INDEX members_approved_by_user_id_idx ON dcab.members (approved_by_user_id);
CREATE INDEX members_status_idx ON dcab.members (status);
CREATE INDEX members_valid_until_idx ON dcab.members (valid_until);
CREATE INDEX members_directory_name_idx ON dcab.members (lower(display_name) text_pattern_ops)
  WHERE directory_visible AND status = 'active';
CREATE TRIGGER members_set_updated_at BEFORE UPDATE ON dcab.members
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

CREATE FUNCTION dcab.members_keep_member_no() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.member_no IS DISTINCT FROM OLD.member_no THEN
    RAISE EXCEPTION 'member_no cannot change' USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER members_keep_member_no BEFORE UPDATE OF member_no ON dcab.members
  FOR EACH ROW EXECUTE PROCEDURE dcab.members_keep_member_no();

-- 5. member_id_cards: digital QR ID cards ------------------------------------
CREATE TABLE dcab.member_id_cards (
  id                 uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  member_id          uuid NOT NULL REFERENCES dcab.members (id) ON DELETE RESTRICT,
  verify_code        text NOT NULL
                     CONSTRAINT member_id_cards_verify_code_format CHECK (verify_code ~ '^[A-Za-z0-9_-]{22,64}$'),
  status             text NOT NULL DEFAULT 'active'
                     CONSTRAINT member_id_cards_status_valid CHECK (status IN ('active', 'replaced', 'revoked')),
  issued_at          timestamptz NOT NULL DEFAULT now(),
  valid_until        date NULL,
  issued_by_user_id  uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  revoked_at         timestamptz NULL,
  revoke_reason      text NULL
                     CONSTRAINT member_id_cards_revoke_reason_length CHECK (char_length(revoke_reason) BETWEEN 1 AND 500),
  created_at         timestamptz NOT NULL DEFAULT now(),
  updated_at         timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT member_id_cards_verify_code_key UNIQUE (verify_code),
  CONSTRAINT member_id_cards_active_not_revoked CHECK ((status = 'active') = (revoked_at IS NULL)),
  CONSTRAINT member_id_cards_revoked_has_reason CHECK (status <> 'revoked' OR revoke_reason IS NOT NULL)
);
CREATE INDEX member_id_cards_member_id_idx ON dcab.member_id_cards (member_id);
CREATE INDEX member_id_cards_issued_by_user_id_idx ON dcab.member_id_cards (issued_by_user_id);
-- One live card per member.
CREATE UNIQUE INDEX member_id_cards_one_active_per_member ON dcab.member_id_cards (member_id)
  WHERE status = 'active';
CREATE TRIGGER member_id_cards_set_updated_at BEFORE UPDATE ON dcab.member_id_cards
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

CREATE FUNCTION dcab.member_id_cards_keep_verify_code() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.verify_code IS DISTINCT FROM OLD.verify_code THEN
    RAISE EXCEPTION 'verify_code cannot change' USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER member_id_cards_keep_verify_code BEFORE UPDATE OF verify_code ON dcab.member_id_cards
  FOR EACH ROW EXECUTE PROCEDURE dcab.member_id_cards_keep_verify_code();

-- 6. member_number_counters and dcab.next_member_no() -------------------------
CREATE TABLE dcab.member_number_counters (
  id           uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  year         integer NOT NULL
               CONSTRAINT member_number_counters_year_range CHECK (year BETWEEN 2000 AND 2100),
  last_number  integer NOT NULL DEFAULT 0
               CONSTRAINT member_number_counters_last_number_nonneg CHECK (last_number >= 0),
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT member_number_counters_year_key UNIQUE (year)
);
CREATE TRIGGER member_number_counters_set_updated_at BEFORE UPDATE ON dcab.member_number_counters
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- Next member number for a year, e.g. DCAB-2026-0001. The counter row lock
-- serialises concurrent approvals; a rolled-back approval uses no number.
CREATE FUNCTION dcab.next_member_no(p_year integer) RETURNS text
LANGUAGE plpgsql VOLATILE AS $$
DECLARE n integer;
BEGIN
  INSERT INTO dcab.member_number_counters AS c (year, last_number) VALUES (p_year, 1)
  ON CONFLICT (year) DO UPDATE SET last_number = c.last_number + 1
  RETURNING c.last_number INTO n;
  RETURN 'DCAB-' || p_year::text || '-' || lpad(n::text, greatest(4, char_length(n::text)), '0');
END
$$;

-- Grants (default privileges from 0001 already give dcenter_app SELECT, INSERT, UPDATE)
REVOKE ALL ON FUNCTION dcab.application_documents_guard_delete() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.members_keep_member_no() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.member_id_cards_keep_verify_code() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.next_member_no(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION dcab.next_member_no(integer) TO dcenter_app;
GRANT DELETE ON dcab.application_documents TO dcenter_app;
