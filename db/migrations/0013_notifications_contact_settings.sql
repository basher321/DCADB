-- DB-08 Site settings, receipts, notifications, outbound messages, contact
-- messages and reporting views (specs/db/08_notifications_contact_settings.md).
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

-- 1. site_settings ------------------------------------------------------------------
CREATE TABLE dcab.site_settings (
  id           uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  key          text NOT NULL CONSTRAINT site_settings_key_format CHECK (key ~ '^[a-z][a-z0-9_.]{1,60}$'),
  value        jsonb NOT NULL,
  description  text NULL CONSTRAINT site_settings_description_length CHECK (char_length(description) <= 300),
  is_public    boolean NOT NULL DEFAULT true,
  updated_by   uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT site_settings_key_key UNIQUE (key)
);
CREATE INDEX site_settings_updated_by_idx ON dcab.site_settings (updated_by);
CREATE TRIGGER site_settings_set_updated_at BEFORE UPDATE ON dcab.site_settings
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 2. receipts (one per posted payment) ----------------------------------------------------
CREATE TABLE dcab.receipts (
  id               uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  payment_id       uuid NOT NULL REFERENCES dcab.payments (id) ON DELETE RESTRICT,
  receipt_no       text NOT NULL DEFAULT dcab.next_doc_no('RCPT', 'receipt', 5)
                   CONSTRAINT receipts_receipt_no_format CHECK (receipt_no ~ '^RCPT-[0-9]{4}-[0-9]{5,}$'),
  issued_at        timestamptz NOT NULL DEFAULT now(),
  pdf_storage_key  text NULL CONSTRAINT receipts_pdf_storage_key_format
                   CHECK (pdf_storage_key ~ '^[a-z0-9][a-z0-9/_.-]*$' AND char_length(pdf_storage_key) <= 300
                          AND strpos(pdf_storage_key, '..') = 0),
  pdf_sha256       text NULL CONSTRAINT receipts_pdf_sha256_hex CHECK (pdf_sha256 ~ '^[0-9a-f]{64}$'),
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT receipts_payment_id_key UNIQUE (payment_id),
  CONSTRAINT receipts_receipt_no_key UNIQUE (receipt_no),
  CONSTRAINT receipts_pdf_pair CHECK ((pdf_storage_key IS NULL) = (pdf_sha256 IS NULL))
);
CREATE TRIGGER receipts_set_updated_at BEFORE UPDATE ON dcab.receipts
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- A receipt is issued only for a posted payment, is never deleted, and may only
-- have its PDF filled in once.
CREATE FUNCTION dcab.receipts_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF (SELECT status FROM dcab.payments WHERE id = NEW.payment_id) IS DISTINCT FROM 'posted' THEN
      RAISE EXCEPTION 'payment is not posted' USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
  END IF;
  IF TG_OP = 'UPDATE' AND OLD.pdf_storage_key IS NULL AND NEW.pdf_storage_key IS NOT NULL
     AND (to_jsonb(NEW) - ARRAY['pdf_storage_key', 'pdf_sha256', 'updated_at'])
       = (to_jsonb(OLD) - ARRAY['pdf_storage_key', 'pdf_sha256', 'updated_at']) THEN
    RETURN NEW;
  END IF;
  RAISE EXCEPTION 'receipts is append-only' USING ERRCODE = 'restrict_violation';
END
$$;
CREATE TRIGGER receipts_guard BEFORE INSERT OR UPDATE OR DELETE ON dcab.receipts
  FOR EACH ROW EXECUTE PROCEDURE dcab.receipts_guard();

-- Daily finance report by Dhaka date of posting.
CREATE INDEX payments_posted_day_idx ON dcab.payments (((posted_at AT TIME ZONE 'Asia/Dhaka')::date))
  WHERE status = 'posted';

-- 3. notifications (in-portal messages) ----------------------------------------------------
CREATE TABLE dcab.notifications (
  id          uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  kind        text NOT NULL CONSTRAINT notifications_kind_valid CHECK (kind IN (
                'application', 'payment', 'membership', 'event', 'training', 'certificate', 'notice', 'system')),
  title       text NOT NULL CONSTRAINT notifications_title_length CHECK (char_length(title) BETWEEN 1 AND 200),
  body        text NULL CONSTRAINT notifications_body_length CHECK (char_length(body) <= 2000),
  link_url    text NULL CONSTRAINT notifications_link_url_format
              CHECK ((link_url ~ '^https://' OR link_url ~ '^/') AND char_length(link_url) <= 500),
  read_at     timestamptz NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX notifications_user_created_idx ON dcab.notifications (user_id, created_at DESC);
CREATE INDEX notifications_unread_idx ON dcab.notifications (user_id) WHERE read_at IS NULL;
CREATE TRIGGER notifications_set_updated_at BEFORE UPDATE ON dcab.notifications
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 4. outbound_messages (email and SMS queue) ---------------------------------------------------
CREATE TABLE dcab.outbound_messages (
  id                   uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  channel              text NOT NULL CONSTRAINT outbound_messages_channel_valid CHECK (channel IN ('email', 'sms')),
  to_address           text NOT NULL CONSTRAINT outbound_messages_to_address_length CHECK (char_length(to_address) <= 254),
  user_id              uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  notification_id      uuid NULL REFERENCES dcab.notifications (id) ON DELETE RESTRICT,
  template             text NULL CONSTRAINT outbound_messages_template_format CHECK (template ~ '^[a-z0-9_.]{2,60}$'),
  subject              text NULL CONSTRAINT outbound_messages_subject_length CHECK (char_length(subject) BETWEEN 1 AND 200),
  body                 text NOT NULL CONSTRAINT outbound_messages_body_length CHECK (char_length(body) BETWEEN 1 AND 20000),
  status               text NOT NULL DEFAULT 'queued' CONSTRAINT outbound_messages_status_valid CHECK (status IN (
                         'queued', 'sending', 'sent', 'failed', 'cancelled')),
  attempts             integer NOT NULL DEFAULT 0 CONSTRAINT outbound_messages_attempts_range CHECK (attempts BETWEEN 0 AND 20),
  next_attempt_at      timestamptz NOT NULL DEFAULT now(),
  sent_at              timestamptz NULL,
  provider_message_id  text NULL CONSTRAINT outbound_messages_provider_id_length CHECK (char_length(provider_message_id) <= 120),
  last_error           text NULL CONSTRAINT outbound_messages_last_error_length CHECK (char_length(last_error) BETWEEN 1 AND 1000),
  created_at           timestamptz NOT NULL DEFAULT now(),
  updated_at           timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT outbound_messages_email_address CHECK (channel <> 'email' OR to_address ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
  CONSTRAINT outbound_messages_sms_address CHECK (channel <> 'sms' OR to_address ~ '^\+8801[3-9][0-9]{8}$'),
  CONSTRAINT outbound_messages_email_subject CHECK (channel <> 'email' OR subject IS NOT NULL),
  CONSTRAINT outbound_messages_sent_consistent CHECK ((status = 'sent') = (sent_at IS NOT NULL)),
  CONSTRAINT outbound_messages_failed_has_error CHECK (status <> 'failed' OR last_error IS NOT NULL)
);
CREATE INDEX outbound_messages_queue_idx ON dcab.outbound_messages (status, next_attempt_at);
CREATE INDEX outbound_messages_user_id_idx ON dcab.outbound_messages (user_id);
CREATE INDEX outbound_messages_notification_id_idx ON dcab.outbound_messages (notification_id);
CREATE TRIGGER outbound_messages_set_updated_at BEFORE UPDATE ON dcab.outbound_messages
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 5. contact_messages (public contact form) ----------------------------------------------------
CREATE TABLE dcab.contact_messages (
  id           uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  name         text NOT NULL CONSTRAINT contact_messages_name_length CHECK (char_length(name) BETWEEN 2 AND 120),
  email        text NOT NULL CONSTRAINT contact_messages_email_format CHECK (email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
  phone        text NULL CONSTRAINT contact_messages_phone_format CHECK (phone ~ '^\+8801[3-9][0-9]{8}$'),
  subject      text NOT NULL CONSTRAINT contact_messages_subject_length CHECK (char_length(subject) BETWEEN 2 AND 200),
  message      text NOT NULL CONSTRAINT contact_messages_message_length CHECK (char_length(message) BETWEEN 2 AND 5000),
  status       text NOT NULL DEFAULT 'new' CONSTRAINT contact_messages_status_valid CHECK (status IN (
                 'new', 'in_progress', 'replied', 'closed', 'spam')),
  assigned_to  uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  replied_at   timestamptz NULL,
  ip           inet NULL,
  user_agent   text NULL CONSTRAINT contact_messages_user_agent_length CHECK (char_length(user_agent) <= 500),
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT contact_messages_replied_has_time CHECK (status <> 'replied' OR replied_at IS NOT NULL)
);
CREATE INDEX contact_messages_inbox_idx ON dcab.contact_messages (status, created_at DESC);
CREATE INDEX contact_messages_assigned_to_idx ON dcab.contact_messages (assigned_to);
CREATE TRIGGER contact_messages_set_updated_at BEFORE UPDATE ON dcab.contact_messages
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- Views ------------------------------------------------------------------------------------------
CREATE VIEW dcab.site_settings_public_v AS
  SELECT key, value, updated_at FROM dcab.site_settings WHERE is_public;

-- The website Leadership page: the active central committee in serial order.
CREATE VIEW dcab.leadership_v AS
  SELECT committee_name, person_id, full_name, position, position_label, position_rank, position_order,
         designation, bio, photo_storage_key, public_email, public_phone
  FROM dcab.committee_public_v
  WHERE committee_kind = 'central'
  ORDER BY position_rank, position_order, full_name;

-- A person's invoices with the posted payment and receipt (member portal Payments tab).
CREATE VIEW dcab.member_payments_v AS
  SELECT i.user_id, i.member_id, i.id AS invoice_id, i.invoice_no, i.purpose, i.description,
         i.total_poisha, i.status AS invoice_status, i.due_on, i.paid_at, i.created_at,
         p.id AS payment_id, p.method AS payment_method, p.amount_poisha AS payment_amount_poisha,
         p.posted_at, r.receipt_no, r.pdf_storage_key AS receipt_pdf_storage_key
  FROM dcab.invoices i
  LEFT JOIN dcab.payments p ON p.invoice_id = i.id AND p.status = 'posted'
  LEFT JOIN dcab.receipts r ON r.payment_id = p.id;

-- Posted money per Dhaka day and method (admin finance dashboard).
CREATE VIEW dcab.finance_daily_v AS
  SELECT ((posted_at AT TIME ZONE 'Asia/Dhaka')::date) AS day, method,
         count(*) AS payments_count, sum(amount_poisha)::bigint AS amount_poisha
  FROM dcab.payments
  WHERE status = 'posted'
  GROUP BY ((posted_at AT TIME ZONE 'Asia/Dhaka')::date), method;

-- Guards (CLAUDE.md, specs/db/03c_owner_guards.md) and grants --------------------------------------
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['site_settings', 'receipts', 'notifications', 'outbound_messages', 'contact_messages'] LOOP
    EXECUTE format('CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
    EXECUTE format('CREATE TRIGGER _guard_owner_only BEFORE DELETE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
  END LOOP;
END
$$;
REVOKE ALL ON FUNCTION dcab.receipts_guard() FROM PUBLIC;

-- Starting settings (home page blocks word for word from the reference design;
-- emoji as JSON \u escapes so this file stays ASCII). Contact email and phone
-- are left empty: the reference only has placeholders; the admin fills them in.
INSERT INTO dcab.site_settings (key, value, description) VALUES
  ('home.member_benefits',
   '[{"icon": "\ud83e\udeaa", "title": "Digital QR ID", "text": "Verified everywhere"},
     {"icon": "\ud83d\uddf3\ufe0f", "title": "Voting rights", "text": "Shape the association"},
     {"icon": "\ud83c\udf93", "title": "Training", "text": "Workshops and courses"},
     {"icon": "\ud83e\udd1d", "title": "Networking", "text": "Meet industry peers"},
     {"icon": "\ud83d\udcdc", "title": "Certificates", "text": "Verified credentials"},
     {"icon": "\ud83d\udcc7", "title": "Directory listing", "text": "Be found by members"}]',
   'Home page Member benefits cards'),
  ('home.member_benefits_badge', '["Stronger network", "Brighter future"]', 'Home page Member benefits badge lines'),
  ('home.portals',
   '[{"icon": "\ud83d\udc64", "title": "Member Portal", "subtitle": "Your digital ID and dues", "text": "Sign in to view your QR digital ID, certificates, payments and renewal status.", "button": "Open portal", "href": "/member"},
     {"icon": "\ud83d\udee1\ufe0f", "title": "Admin Portal", "subtitle": "Manage members and approvals", "text": "Review applications, manage payments, events and content from one secure dashboard.", "button": "Admin login", "href": "/admin"},
     {"icon": "\ud83d\udcdd", "title": "Apply Online", "subtitle": "Join in a few minutes", "text": "Fill in the form, upload documents, pay securely and track your application online.", "button": "Apply now", "href": "/apply"}]',
   'Home page Our portal cards'),
  ('contact', '{"address": "Dhaka, Bangladesh", "email": null, "phone": null}', 'Contact details shown in the footer and contact page'),
  ('social', '{"linkedin": "https://www.linkedin.com/company/data-center-association-of-bangladesh/"}', 'Social media links')
ON CONFLICT (key) DO NOTHING;
