-- DB-06 Events, training and certificates (specs/db/06_events_training.md).
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

-- 1. events --------------------------------------------------------------------
CREATE TABLE dcab.events (
  id                      uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  slug                    text NOT NULL CONSTRAINT events_slug_format CHECK (slug ~ '^[a-z0-9-]{3,80}$'),
  title                   text NOT NULL CONSTRAINT events_title_length CHECK (char_length(title) BETWEEN 3 AND 160),
  summary                 text NULL CONSTRAINT events_summary_length CHECK (char_length(summary) <= 300),
  description             text NULL CONSTRAINT events_description_length CHECK (char_length(description) <= 10000),
  kind                    text NOT NULL CONSTRAINT events_kind_valid CHECK (kind IN (
                            'agm', 'conference', 'workshop', 'seminar', 'networking', 'webinar', 'meeting', 'other')),
  audience                text NOT NULL DEFAULT 'members_only' CONSTRAINT events_audience_valid CHECK (audience IN ('members_only', 'public')),
  mode                    text NOT NULL CONSTRAINT events_mode_valid CHECK (mode IN ('in_person', 'online', 'hybrid')),
  venue_name              text NULL CONSTRAINT events_venue_name_length CHECK (char_length(venue_name) <= 160),
  venue_address           text NULL CONSTRAINT events_venue_address_length CHECK (char_length(venue_address) <= 300),
  city                    text NULL CONSTRAINT events_city_length CHECK (char_length(city) <= 80),
  division                text NULL CONSTRAINT events_division_valid CHECK (division IN (
                            'dhaka', 'chattogram', 'rajshahi', 'khulna', 'barishal', 'sylhet', 'rangpur', 'mymensingh')),
  online_url              text NULL CONSTRAINT events_online_url_https CHECK (online_url LIKE 'https://%' AND char_length(online_url) <= 500),
  starts_at               timestamptz NOT NULL,
  ends_at                 timestamptz NOT NULL,
  registration_opens_at   timestamptz NULL,
  registration_closes_at  timestamptz NULL,
  capacity                integer NULL CONSTRAINT events_capacity_positive CHECK (capacity > 0),
  fee_member_poisha       bigint NOT NULL DEFAULT 0 CONSTRAINT events_fee_member_nonneg CHECK (fee_member_poisha >= 0),
  fee_public_poisha       bigint NULL CONSTRAINT events_fee_public_nonneg CHECK (fee_public_poisha >= 0),
  cover_storage_key       text NULL CONSTRAINT events_cover_storage_key_format
                          CHECK (cover_storage_key ~ '^[a-z0-9][a-z0-9/_.-]*$' AND char_length(cover_storage_key) <= 300
                                 AND strpos(cover_storage_key, '..') = 0),
  is_featured             boolean NOT NULL DEFAULT false,
  status                  text NOT NULL DEFAULT 'draft' CONSTRAINT events_status_valid CHECK (status IN (
                            'draft', 'published', 'cancelled', 'completed')),
  published_at            timestamptz NULL,
  cancelled_at            timestamptz NULL,
  cancel_reason           text NULL CONSTRAINT events_cancel_reason_length CHECK (char_length(cancel_reason) <= 300),
  created_by              uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  updated_by              uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at              timestamptz NOT NULL DEFAULT now(),
  updated_at              timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT events_slug_key UNIQUE (slug),
  CONSTRAINT events_ends_after_starts CHECK (ends_at > starts_at),
  CONSTRAINT events_registration_window CHECK (registration_closes_at IS NULL OR registration_opens_at IS NULL
                                               OR registration_closes_at > registration_opens_at),
  CONSTRAINT events_venue_needed CHECK (mode = 'online' OR venue_name IS NOT NULL),
  CONSTRAINT events_online_url_needed CHECK (mode = 'in_person' OR online_url IS NOT NULL),
  CONSTRAINT events_public_has_public_fee CHECK ((audience = 'public') = (fee_public_poisha IS NOT NULL)),
  CONSTRAINT events_published_has_time CHECK (status = 'draft' OR published_at IS NOT NULL),
  CONSTRAINT events_cancelled_consistent CHECK ((status = 'cancelled') = (cancelled_at IS NOT NULL))
);
CREATE INDEX events_status_starts_at_idx ON dcab.events (status, starts_at);
CREATE INDEX events_featured_idx ON dcab.events (is_featured, starts_at) WHERE status = 'published';
CREATE INDEX events_created_by_idx ON dcab.events (created_by);
CREATE INDEX events_updated_by_idx ON dcab.events (updated_by);
CREATE TRIGGER events_set_updated_at BEFORE UPDATE ON dcab.events
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 2. event_registrations ----------------------------------------------------------
CREATE TABLE dcab.event_registrations (
  id            uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  event_id      uuid NOT NULL REFERENCES dcab.events (id) ON DELETE RESTRICT,
  user_id       uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  member_id     uuid NULL REFERENCES dcab.members (id) ON DELETE RESTRICT,
  guest_name    text NULL CONSTRAINT event_registrations_guest_name_length CHECK (char_length(guest_name) BETWEEN 2 AND 120),
  guest_email   text NULL CONSTRAINT event_registrations_guest_email_format CHECK (guest_email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
  guest_phone   text NULL CONSTRAINT event_registrations_guest_phone_format CHECK (guest_phone ~ '^\+8801[3-9][0-9]{8}$'),
  ticket_code   text NOT NULL CONSTRAINT event_registrations_ticket_code_format CHECK (ticket_code ~ '^[A-Z2-7]{10}$'),
  status        text NOT NULL CONSTRAINT event_registrations_status_valid CHECK (status IN (
                  'pending_payment', 'confirmed', 'waitlisted', 'cancelled')),
  fee_poisha    bigint NOT NULL CONSTRAINT event_registrations_fee_nonneg CHECK (fee_poisha >= 0),
  confirmed_at  timestamptz NULL,
  cancelled_at  timestamptz NULL,
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT event_registrations_ticket_code_key UNIQUE (ticket_code),
  CONSTRAINT event_registrations_who CHECK (user_id IS NOT NULL OR (guest_name IS NOT NULL AND guest_email IS NOT NULL)),
  CONSTRAINT event_registrations_confirmed_consistent CHECK ((status = 'confirmed') = (confirmed_at IS NOT NULL)),
  CONSTRAINT event_registrations_cancelled_consistent CHECK ((status = 'cancelled') = (cancelled_at IS NOT NULL))
);
CREATE INDEX event_registrations_event_status_idx ON dcab.event_registrations (event_id, status);
CREATE INDEX event_registrations_user_id_idx ON dcab.event_registrations (user_id);
CREATE INDEX event_registrations_member_id_idx ON dcab.event_registrations (member_id);
CREATE UNIQUE INDEX event_registrations_one_per_user ON dcab.event_registrations (event_id, user_id)
  WHERE status <> 'cancelled' AND user_id IS NOT NULL;
CREATE UNIQUE INDEX event_registrations_one_per_guest ON dcab.event_registrations (event_id, lower(guest_email))
  WHERE status <> 'cancelled' AND guest_email IS NOT NULL;
CREATE TRIGGER event_registrations_set_updated_at BEFORE UPDATE ON dcab.event_registrations
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 3. event_attendance ---------------------------------------------------------------
CREATE TABLE dcab.event_attendance (
  id               uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  registration_id  uuid NOT NULL REFERENCES dcab.event_registrations (id) ON DELETE RESTRICT,
  checked_in_at    timestamptz NOT NULL DEFAULT now(),
  checked_in_by    uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  method           text NOT NULL CONSTRAINT event_attendance_method_valid CHECK (method IN ('qr_scan', 'manual')),
  created_at       timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT event_attendance_registration_id_key UNIQUE (registration_id)
);
CREATE INDEX event_attendance_checked_in_by_idx ON dcab.event_attendance (checked_in_by);

-- 4. training_courses -----------------------------------------------------------------
CREATE TABLE dcab.training_courses (
  id                 uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  slug               text NOT NULL CONSTRAINT training_courses_slug_format CHECK (slug ~ '^[a-z0-9-]{3,80}$'),
  title              text NOT NULL CONSTRAINT training_courses_title_length CHECK (char_length(title) BETWEEN 3 AND 160),
  summary            text NULL CONSTRAINT training_courses_summary_length CHECK (char_length(summary) <= 300),
  description        text NULL CONSTRAINT training_courses_description_length CHECK (char_length(description) <= 10000),
  cpd_points         integer NOT NULL DEFAULT 0 CONSTRAINT training_courses_cpd_points_range CHECK (cpd_points BETWEEN 0 AND 100),
  duration_text      text NULL CONSTRAINT training_courses_duration_text_length CHECK (char_length(duration_text) <= 40),
  mode               text NOT NULL CONSTRAINT training_courses_mode_valid CHECK (mode IN ('in_person', 'online', 'hybrid')),
  starts_on          date NULL,
  ends_on            date NULL,
  capacity           integer NULL CONSTRAINT training_courses_capacity_positive CHECK (capacity > 0),
  fee_member_poisha  bigint NOT NULL DEFAULT 0 CONSTRAINT training_courses_fee_member_nonneg CHECK (fee_member_poisha >= 0),
  fee_public_poisha  bigint NULL CONSTRAINT training_courses_fee_public_nonneg CHECK (fee_public_poisha >= 0),
  cover_storage_key  text NULL CONSTRAINT training_courses_cover_storage_key_format
                     CHECK (cover_storage_key ~ '^[a-z0-9][a-z0-9/_.-]*$' AND char_length(cover_storage_key) <= 300
                            AND strpos(cover_storage_key, '..') = 0),
  status             text NOT NULL DEFAULT 'draft' CONSTRAINT training_courses_status_valid CHECK (status IN (
                       'draft', 'published', 'cancelled', 'completed')),
  published_at       timestamptz NULL,
  created_by         uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at         timestamptz NOT NULL DEFAULT now(),
  updated_at         timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT training_courses_slug_key UNIQUE (slug),
  CONSTRAINT training_courses_ends_after_starts CHECK (ends_on >= starts_on),
  CONSTRAINT training_courses_published_has_time CHECK (status = 'draft' OR published_at IS NOT NULL)
);
CREATE INDEX training_courses_status_starts_on_idx ON dcab.training_courses (status, starts_on);
CREATE INDEX training_courses_created_by_idx ON dcab.training_courses (created_by);
CREATE TRIGGER training_courses_set_updated_at BEFORE UPDATE ON dcab.training_courses
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 5. training_enrolments ------------------------------------------------------------------
CREATE TABLE dcab.training_enrolments (
  id                  uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  course_id           uuid NOT NULL REFERENCES dcab.training_courses (id) ON DELETE RESTRICT,
  user_id             uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  member_id           uuid NULL REFERENCES dcab.members (id) ON DELETE RESTRICT,
  status              text NOT NULL CONSTRAINT training_enrolments_status_valid CHECK (status IN (
                        'pending_payment', 'enrolled', 'completed', 'withdrawn', 'failed')),
  fee_poisha          bigint NOT NULL CONSTRAINT training_enrolments_fee_nonneg CHECK (fee_poisha >= 0),
  enrolled_at         timestamptz NULL,
  completed_at        timestamptz NULL,
  cpd_points_awarded  integer NOT NULL DEFAULT 0 CONSTRAINT training_enrolments_cpd_range CHECK (cpd_points_awarded BETWEEN 0 AND 100),
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT training_enrolments_completed_consistent CHECK ((status = 'completed') = (completed_at IS NOT NULL)),
  CONSTRAINT training_enrolments_cpd_only_completed CHECK (status = 'completed' OR cpd_points_awarded = 0)
);
CREATE INDEX training_enrolments_course_id_idx ON dcab.training_enrolments (course_id);
CREATE INDEX training_enrolments_user_completed_idx ON dcab.training_enrolments (user_id, completed_at);
CREATE INDEX training_enrolments_member_id_idx ON dcab.training_enrolments (member_id);
CREATE UNIQUE INDEX training_enrolments_one_per_user ON dcab.training_enrolments (course_id, user_id)
  WHERE status NOT IN ('withdrawn', 'failed');
CREATE TRIGGER training_enrolments_set_updated_at BEFORE UPDATE ON dcab.training_enrolments
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 6. certificates -------------------------------------------------------------------------
CREATE TABLE dcab.certificates (
  id                    uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  certificate_no        text NOT NULL DEFAULT dcab.next_doc_no('CERT', 'certificate', 5)
                        CONSTRAINT certificates_certificate_no_format CHECK (certificate_no ~ '^CERT-[0-9]{4}-[0-9]{5,}$'),
  verify_code           text NOT NULL CONSTRAINT certificates_verify_code_format CHECK (verify_code ~ '^[A-Z2-7]{16}$'),
  kind                  text NOT NULL CONSTRAINT certificates_kind_valid CHECK (kind IN ('membership', 'training', 'event_attendance')),
  user_id               uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  member_id             uuid NULL REFERENCES dcab.members (id) ON DELETE RESTRICT,
  membership_period_id  uuid NULL REFERENCES dcab.membership_periods (id) ON DELETE RESTRICT,
  enrolment_id          uuid NULL REFERENCES dcab.training_enrolments (id) ON DELETE RESTRICT,
  registration_id       uuid NULL REFERENCES dcab.event_registrations (id) ON DELETE RESTRICT,
  title                 text NOT NULL CONSTRAINT certificates_title_length CHECK (char_length(title) BETWEEN 3 AND 200),
  recipient_name        text NOT NULL CONSTRAINT certificates_recipient_name_length CHECK (char_length(recipient_name) BETWEEN 2 AND 120),
  issued_on             date NOT NULL,
  pdf_storage_key       text NULL CONSTRAINT certificates_pdf_storage_key_format
                        CHECK (pdf_storage_key ~ '^[a-z0-9][a-z0-9/_.-]*$' AND char_length(pdf_storage_key) <= 300
                               AND strpos(pdf_storage_key, '..') = 0),
  pdf_sha256            text NULL CONSTRAINT certificates_pdf_sha256_hex CHECK (pdf_sha256 ~ '^[0-9a-f]{64}$'),
  status                text NOT NULL DEFAULT 'valid' CONSTRAINT certificates_status_valid CHECK (status IN ('valid', 'revoked')),
  revoked_at            timestamptz NULL,
  revoke_reason         text NULL CONSTRAINT certificates_revoke_reason_length CHECK (char_length(revoke_reason) BETWEEN 1 AND 300),
  created_at            timestamptz NOT NULL DEFAULT now(),
  updated_at            timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT certificates_certificate_no_key UNIQUE (certificate_no),
  CONSTRAINT certificates_verify_code_key UNIQUE (verify_code),
  CONSTRAINT certificates_membership_source CHECK (kind <> 'membership' OR membership_period_id IS NOT NULL),
  CONSTRAINT certificates_training_source CHECK (kind <> 'training' OR enrolment_id IS NOT NULL),
  CONSTRAINT certificates_attendance_source CHECK (kind <> 'event_attendance' OR registration_id IS NOT NULL),
  CONSTRAINT certificates_revoked_consistent CHECK ((status = 'revoked') = (revoked_at IS NOT NULL AND revoke_reason IS NOT NULL)),
  CONSTRAINT certificates_pdf_pair CHECK ((pdf_storage_key IS NULL) = (pdf_sha256 IS NULL))
);
CREATE INDEX certificates_user_id_idx ON dcab.certificates (user_id, issued_on DESC);
CREATE INDEX certificates_member_id_idx ON dcab.certificates (member_id);
CREATE INDEX certificates_membership_period_id_idx ON dcab.certificates (membership_period_id);
CREATE INDEX certificates_enrolment_id_idx ON dcab.certificates (enrolment_id);
CREATE INDEX certificates_registration_id_idx ON dcab.certificates (registration_id);
CREATE UNIQUE INDEX certificates_one_valid_per_period ON dcab.certificates (membership_period_id)
  WHERE status = 'valid' AND membership_period_id IS NOT NULL;
CREATE UNIQUE INDEX certificates_one_valid_per_enrolment ON dcab.certificates (enrolment_id)
  WHERE status = 'valid' AND enrolment_id IS NOT NULL;
CREATE UNIQUE INDEX certificates_one_valid_per_registration ON dcab.certificates (registration_id)
  WHERE status = 'valid' AND registration_id IS NOT NULL;
CREATE TRIGGER certificates_set_updated_at BEFORE UPDATE ON dcab.certificates
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 7. Additions to invoices (new nullable columns; constraints NOT VALID then VALIDATE) --------
ALTER TABLE dcab.invoices
  ADD COLUMN event_registration_id uuid NULL,
  ADD COLUMN training_enrolment_id uuid NULL;
ALTER TABLE dcab.invoices
  ADD CONSTRAINT invoices_event_registration_id_fkey FOREIGN KEY (event_registration_id)
    REFERENCES dcab.event_registrations (id) ON DELETE RESTRICT NOT VALID,
  ADD CONSTRAINT invoices_training_enrolment_id_fkey FOREIGN KEY (training_enrolment_id)
    REFERENCES dcab.training_enrolments (id) ON DELETE RESTRICT NOT VALID,
  ADD CONSTRAINT invoices_event_fee_link CHECK (purpose <> 'event_fee' OR event_registration_id IS NOT NULL) NOT VALID,
  ADD CONSTRAINT invoices_training_fee_link CHECK (purpose <> 'training_fee' OR training_enrolment_id IS NOT NULL) NOT VALID;
ALTER TABLE dcab.invoices VALIDATE CONSTRAINT invoices_event_registration_id_fkey;
ALTER TABLE dcab.invoices VALIDATE CONSTRAINT invoices_training_enrolment_id_fkey;
ALTER TABLE dcab.invoices VALIDATE CONSTRAINT invoices_event_fee_link;
ALTER TABLE dcab.invoices VALIDATE CONSTRAINT invoices_training_fee_link;
CREATE INDEX invoices_event_registration_id_idx ON dcab.invoices (event_registration_id);
CREATE INDEX invoices_training_enrolment_id_idx ON dcab.invoices (training_enrolment_id);
CREATE UNIQUE INDEX invoices_one_live_per_registration ON dcab.invoices (event_registration_id)
  WHERE status IN ('open', 'paid') AND event_registration_id IS NOT NULL;
CREATE UNIQUE INDEX invoices_one_live_per_enrolment ON dcab.invoices (training_enrolment_id)
  WHERE status IN ('open', 'paid') AND training_enrolment_id IS NOT NULL;

-- Trigger functions -------------------------------------------------------------------------
-- Triggers fire in name order: *_10_open, *_20_members_only, *_30_capacity.

CREATE FUNCTION dcab.event_registrations_open() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE e record;
BEGIN
  SELECT status, ends_at, registration_opens_at, registration_closes_at INTO e
  FROM dcab.events WHERE id = NEW.event_id;
  IF e.status IS DISTINCT FROM 'published' OR e.ends_at <= now()
     OR (e.registration_opens_at IS NOT NULL AND now() < e.registration_opens_at)
     OR (e.registration_closes_at IS NOT NULL AND now() > e.registration_closes_at) THEN
    RAISE EXCEPTION 'registration is closed' USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN NEW;
END
$$;

CREATE FUNCTION dcab.event_registrations_members_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF (SELECT audience FROM dcab.events WHERE id = NEW.event_id) = 'members_only'
     AND NOT EXISTS (SELECT 1 FROM dcab.members m
                     WHERE m.id = NEW.member_id AND m.status = 'active' AND m.user_id = NEW.user_id) THEN
    RAISE EXCEPTION 'members only event' USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN NEW;
END
$$;

CREATE FUNCTION dcab.event_registrations_capacity() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE cap integer; n integer;
BEGIN
  IF NEW.status IN ('confirmed', 'pending_payment')
     AND (TG_OP = 'INSERT' OR OLD.status NOT IN ('confirmed', 'pending_payment')) THEN
    -- Lock the event so two registrations for the last seat are counted one after the other.
    SELECT capacity INTO cap FROM dcab.events WHERE id = NEW.event_id FOR UPDATE;
    IF cap IS NOT NULL THEN
      SELECT count(*) INTO n FROM dcab.event_registrations
      WHERE event_id = NEW.event_id AND status IN ('confirmed', 'pending_payment') AND id <> NEW.id;
      IF n >= cap THEN
        RAISE EXCEPTION 'event is full' USING ERRCODE = 'restrict_violation';
      END IF;
    END IF;
  END IF;
  RETURN NEW;
END
$$;

CREATE TRIGGER event_registrations_10_open BEFORE INSERT ON dcab.event_registrations
  FOR EACH ROW EXECUTE PROCEDURE dcab.event_registrations_open();
CREATE TRIGGER event_registrations_20_members_only BEFORE INSERT ON dcab.event_registrations
  FOR EACH ROW EXECUTE PROCEDURE dcab.event_registrations_members_only();
CREATE TRIGGER event_registrations_30_capacity BEFORE INSERT OR UPDATE OF status ON dcab.event_registrations
  FOR EACH ROW EXECUTE PROCEDURE dcab.event_registrations_capacity();

CREATE FUNCTION dcab.training_enrolments_members_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF (SELECT fee_public_poisha FROM dcab.training_courses WHERE id = NEW.course_id) IS NULL
     AND NOT EXISTS (SELECT 1 FROM dcab.members m
                     WHERE m.id = NEW.member_id AND m.status = 'active' AND m.user_id = NEW.user_id) THEN
    RAISE EXCEPTION 'members only course' USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN NEW;
END
$$;

CREATE FUNCTION dcab.training_enrolments_capacity() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE cap integer; n integer;
BEGIN
  IF NEW.status IN ('pending_payment', 'enrolled', 'completed')
     AND (TG_OP = 'INSERT' OR OLD.status NOT IN ('pending_payment', 'enrolled', 'completed')) THEN
    SELECT capacity INTO cap FROM dcab.training_courses WHERE id = NEW.course_id FOR UPDATE;
    IF cap IS NOT NULL THEN
      SELECT count(*) INTO n FROM dcab.training_enrolments
      WHERE course_id = NEW.course_id AND status IN ('pending_payment', 'enrolled', 'completed') AND id <> NEW.id;
      IF n >= cap THEN
        RAISE EXCEPTION 'course is full' USING ERRCODE = 'restrict_violation';
      END IF;
    END IF;
  END IF;
  RETURN NEW;
END
$$;

CREATE TRIGGER training_enrolments_20_members_only BEFORE INSERT ON dcab.training_enrolments
  FOR EACH ROW EXECUTE PROCEDURE dcab.training_enrolments_members_only();
CREATE TRIGGER training_enrolments_30_capacity BEFORE INSERT OR UPDATE OF status ON dcab.training_enrolments
  FOR EACH ROW EXECUTE PROCEDURE dcab.training_enrolments_capacity();

CREATE FUNCTION dcab.event_attendance_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'event_attendance is append-only' USING ERRCODE = 'restrict_violation';
END
$$;
CREATE TRIGGER event_attendance_append_only BEFORE UPDATE OR DELETE ON dcab.event_attendance
  FOR EACH ROW EXECUTE PROCEDURE dcab.event_attendance_append_only();

-- Certificates: never deleted; an UPDATE may only fill the PDF once, or revoke.
CREATE FUNCTION dcab.certificates_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
  rest text[] := ARRAY['updated_at'];
BEGIN
  IF TG_OP = 'DELETE' THEN
    RAISE EXCEPTION 'certificates is append-only' USING ERRCODE = 'restrict_violation';
  END IF;
  IF OLD.pdf_storage_key IS NULL AND NEW.pdf_storage_key IS NOT NULL
     AND (to_jsonb(NEW) - (rest || ARRAY['pdf_storage_key', 'pdf_sha256']))
       = (to_jsonb(OLD) - (rest || ARRAY['pdf_storage_key', 'pdf_sha256'])) THEN
    RETURN NEW;
  END IF;
  IF OLD.status = 'valid' AND NEW.status = 'revoked'
     AND (to_jsonb(NEW) - (rest || ARRAY['status', 'revoked_at', 'revoke_reason']))
       = (to_jsonb(OLD) - (rest || ARRAY['status', 'revoked_at', 'revoke_reason'])) THEN
    RETURN NEW;
  END IF;
  RAISE EXCEPTION 'certificates is append-only' USING ERRCODE = 'restrict_violation';
END
$$;
CREATE TRIGGER certificates_append_only BEFORE UPDATE OR DELETE ON dcab.certificates
  FOR EACH ROW EXECUTE PROCEDURE dcab.certificates_append_only();

-- Views ----------------------------------------------------------------------------------------
CREATE VIEW dcab.event_public_v AS
  SELECT e.id, e.slug, e.title, e.summary, e.description, e.kind, e.audience, e.mode,
         e.venue_name, e.venue_address, e.city, e.division, e.starts_at, e.ends_at,
         e.registration_opens_at, e.registration_closes_at, e.capacity,
         e.fee_member_poisha, e.fee_public_poisha, e.cover_storage_key, e.is_featured, e.status,
         e.published_at, e.cancelled_at, e.cancel_reason, e.created_at, e.updated_at,
         CASE WHEN e.capacity IS NULL THEN NULL
              ELSE greatest(0, e.capacity - (SELECT count(*) FROM dcab.event_registrations r
                                             WHERE r.event_id = e.id
                                               AND r.status IN ('confirmed', 'pending_payment')))::integer
         END AS seats_left
  FROM dcab.events e
  WHERE e.status IN ('published', 'completed');

CREATE VIEW dcab.course_public_v AS
  SELECT c.id, c.slug, c.title, c.summary, c.description, c.cpd_points, c.duration_text, c.mode,
         c.starts_on, c.ends_on, c.capacity, c.fee_member_poisha, c.fee_public_poisha,
         c.cover_storage_key, c.status, c.published_at, c.created_at, c.updated_at,
         CASE WHEN c.capacity IS NULL THEN NULL
              ELSE greatest(0, c.capacity - (SELECT count(*) FROM dcab.training_enrolments t
                                             WHERE t.course_id = c.id
                                               AND t.status IN ('pending_payment', 'enrolled', 'completed')))::integer
         END AS seats_left
  FROM dcab.training_courses c
  WHERE c.status IN ('published', 'completed');

CREATE VIEW dcab.certificate_verification_v AS
  SELECT verify_code, certificate_no, kind, title, recipient_name, issued_on, status,
         (status = 'valid') AS is_valid
  FROM dcab.certificates;

CREATE VIEW dcab.cpd_summary_v AS
  SELECT user_id,
         extract(year FROM completed_at AT TIME ZONE 'Asia/Dhaka')::integer AS year,
         count(*) AS courses_completed,
         sum(cpd_points_awarded) AS cpd_points
  FROM dcab.training_enrolments
  WHERE status = 'completed'
  GROUP BY user_id, extract(year FROM completed_at AT TIME ZONE 'Asia/Dhaka')::integer;

-- Guards (CLAUDE.md, specs/db/03c_owner_guards.md) and grants ----------------------------------
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['events', 'event_registrations', 'event_attendance', 'training_courses',
                           'training_enrolments', 'certificates'] LOOP
    EXECUTE format('CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
    EXECUTE format('CREATE TRIGGER _guard_owner_only BEFORE DELETE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
  END LOOP;
END
$$;

REVOKE UPDATE ON dcab.event_attendance FROM dcenter_app;
REVOKE ALL ON FUNCTION dcab.event_registrations_open() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.event_registrations_members_only() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.event_registrations_capacity() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.training_enrolments_members_only() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.training_enrolments_capacity() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.event_attendance_append_only() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.certificates_append_only() FROM PUBLIC;
