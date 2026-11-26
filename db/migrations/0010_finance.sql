-- DB-05 Finance: invoices, payments, refunds, gateway log (specs/db/05_finance.md).
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

-- Document numbers such as INV-2026-00001 (counter per scope and Dhaka year).
CREATE FUNCTION dcab.next_doc_no(p_prefix text, p_scope text, p_width integer) RETURNS text
LANGUAGE plpgsql VOLATILE AS $$
DECLARE y text := to_char(now() AT TIME ZONE 'Asia/Dhaka', 'YYYY'); n text;
BEGIN
  n := dcab.next_number(p_scope || ':' || y)::text;
  RETURN p_prefix || '-' || y || '-' || lpad(n, greatest(p_width, char_length(n)), '0');
END
$$;

-- 1. invoices ------------------------------------------------------------------
CREATE TABLE dcab.invoices (
  id                    uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  invoice_no            text NOT NULL DEFAULT dcab.next_doc_no('INV', 'invoice', 5)
                        CONSTRAINT invoices_invoice_no_format CHECK (invoice_no ~ '^INV-[0-9]{4}-[0-9]{5,}$'),
  user_id               uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  member_id             uuid NULL REFERENCES dcab.members (id) ON DELETE RESTRICT,
  purpose               text NOT NULL CONSTRAINT invoices_purpose_valid CHECK (purpose IN (
                          'application_fee', 'membership_fee', 'renewal_fee', 'upgrade_fee',
                          'event_fee', 'training_fee', 'donation', 'other')),
  application_id        uuid NULL REFERENCES dcab.membership_applications (id) ON DELETE RESTRICT,
  membership_period_id  uuid NULL REFERENCES dcab.membership_periods (id) ON DELETE RESTRICT,
  change_request_id     uuid NULL REFERENCES dcab.membership_change_requests (id) ON DELETE RESTRICT,
  description           text NOT NULL CONSTRAINT invoices_description_length CHECK (char_length(description) BETWEEN 2 AND 300),
  total_poisha          bigint NOT NULL CONSTRAINT invoices_total_positive CHECK (total_poisha > 0),
  status                text NOT NULL DEFAULT 'open' CONSTRAINT invoices_status_valid CHECK (status IN ('open', 'paid', 'cancelled')),
  due_on                date NULL,
  paid_at               timestamptz NULL,
  cancelled_at          timestamptz NULL,
  cancel_reason         text NULL CONSTRAINT invoices_cancel_reason_length CHECK (char_length(cancel_reason) <= 300),
  created_by            uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at            timestamptz NOT NULL DEFAULT now(),
  updated_at            timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT invoices_invoice_no_key UNIQUE (invoice_no),
  CONSTRAINT invoices_application_fee_link CHECK (purpose <> 'application_fee' OR application_id IS NOT NULL),
  CONSTRAINT invoices_period_fee_link CHECK (purpose NOT IN ('membership_fee', 'renewal_fee') OR membership_period_id IS NOT NULL),
  CONSTRAINT invoices_upgrade_fee_link CHECK (purpose <> 'upgrade_fee' OR change_request_id IS NOT NULL),
  CONSTRAINT invoices_paid_consistent CHECK ((status = 'paid') = (paid_at IS NOT NULL)),
  CONSTRAINT invoices_cancelled_consistent CHECK ((status = 'cancelled') = (cancelled_at IS NOT NULL))
);
CREATE INDEX invoices_user_id_idx ON dcab.invoices (user_id, created_at DESC);
CREATE INDEX invoices_member_id_idx ON dcab.invoices (member_id);
CREATE INDEX invoices_application_id_idx ON dcab.invoices (application_id);
CREATE INDEX invoices_membership_period_id_idx ON dcab.invoices (membership_period_id);
CREATE INDEX invoices_change_request_id_idx ON dcab.invoices (change_request_id);
CREATE INDEX invoices_created_by_idx ON dcab.invoices (created_by);
CREATE INDEX invoices_status_due_on_idx ON dcab.invoices (status, due_on);
CREATE UNIQUE INDEX invoices_one_live_per_application ON dcab.invoices (application_id)
  WHERE status IN ('open', 'paid') AND application_id IS NOT NULL;
CREATE UNIQUE INDEX invoices_one_live_per_period ON dcab.invoices (membership_period_id)
  WHERE status IN ('open', 'paid') AND membership_period_id IS NOT NULL;
CREATE UNIQUE INDEX invoices_one_live_per_change_request ON dcab.invoices (change_request_id)
  WHERE status IN ('open', 'paid') AND change_request_id IS NOT NULL;
CREATE TRIGGER invoices_set_updated_at BEFORE UPDATE ON dcab.invoices
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

CREATE FUNCTION dcab.invoices_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.status <> 'open' THEN
      RAISE EXCEPTION 'invoice is paid only by a posted payment' USING ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
  END IF;
  IF OLD.status = 'paid' THEN
    RAISE EXCEPTION 'paid invoice cannot change' USING ERRCODE = 'restrict_violation';
  END IF;
  -- Only the payments_post trigger (nested, depth > 1) may mark an invoice paid.
  IF NEW.status = 'paid' AND pg_trigger_depth() < 2 THEN
    RAISE EXCEPTION 'invoice is paid only by a posted payment' USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER invoices_guard BEFORE INSERT OR UPDATE ON dcab.invoices
  FOR EACH ROW EXECUTE PROCEDURE dcab.invoices_guard();

-- 2. payments ------------------------------------------------------------------
CREATE TABLE dcab.payments (
  id                  uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  invoice_id          uuid NOT NULL REFERENCES dcab.invoices (id) ON DELETE RESTRICT,
  method              text NOT NULL CONSTRAINT payments_method_valid CHECK (method IN (
                        'sslcommerz', 'bkash_manual', 'nagad_manual', 'rocket_manual', 'bank_manual', 'cash')),
  amount_poisha       bigint NOT NULL CONSTRAINT payments_amount_positive CHECK (amount_poisha > 0),
  status              text NOT NULL DEFAULT 'pending' CONSTRAINT payments_status_valid CHECK (status IN (
                        'pending', 'posted', 'failed', 'rejected')),
  external_txn_id     text NULL CONSTRAINT payments_external_txn_id_format CHECK (external_txn_id ~ '^[A-Za-z0-9-]{4,40}$'),
  payer_account       text NULL CONSTRAINT payments_payer_account_length CHECK (char_length(payer_account) <= 40),
  sslcz_tran_id       text NULL CONSTRAINT payments_sslcz_tran_id_format CHECK (sslcz_tran_id ~ '^[A-Za-z0-9_-]{6,64}$'),
  sslcz_val_id        text NULL CONSTRAINT payments_sslcz_val_id_length CHECK (char_length(sslcz_val_id) BETWEEN 1 AND 100),
  sslcz_bank_tran_id  text NULL CONSTRAINT payments_sslcz_bank_tran_id_length CHECK (char_length(sslcz_bank_tran_id) <= 100),
  sslcz_card_type     text NULL CONSTRAINT payments_sslcz_card_type_length CHECK (char_length(sslcz_card_type) <= 60),
  submitted_by        uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  verified_by         uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  verified_at         timestamptz NULL,
  posted_at           timestamptz NULL,
  failure_reason      text NULL CONSTRAINT payments_failure_reason_length CHECK (char_length(failure_reason) BETWEEN 1 AND 300),
  note                text NULL CONSTRAINT payments_note_length CHECK (char_length(note) <= 500),
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT payments_sslcz_tran_id_key UNIQUE (sslcz_tran_id),
  CONSTRAINT payments_sslcz_val_id_key UNIQUE (sslcz_val_id),
  CONSTRAINT payments_gateway_has_tran_id CHECK ((method = 'sslcommerz') = (sslcz_tran_id IS NOT NULL)),
  CONSTRAINT payments_manual_has_txn_id
    CHECK (method NOT IN ('bkash_manual', 'nagad_manual', 'rocket_manual', 'bank_manual') OR external_txn_id IS NOT NULL),
  CONSTRAINT payments_posted_gateway_validated
    CHECK (status <> 'posted' OR method <> 'sslcommerz' OR sslcz_val_id IS NOT NULL),
  CONSTRAINT payments_posted_manual_verified
    CHECK (status <> 'posted' OR method = 'sslcommerz' OR (verified_by IS NOT NULL AND verified_at IS NOT NULL)),
  CONSTRAINT payments_posted_consistent CHECK ((status = 'posted') = (posted_at IS NOT NULL)),
  CONSTRAINT payments_failure_has_reason CHECK (status NOT IN ('failed', 'rejected') OR failure_reason IS NOT NULL)
);
CREATE INDEX payments_invoice_id_idx ON dcab.payments (invoice_id);
CREATE INDEX payments_submitted_by_idx ON dcab.payments (submitted_by);
CREATE INDEX payments_verified_by_idx ON dcab.payments (verified_by);
CREATE INDEX payments_status_created_at_idx ON dcab.payments (status, created_at);
CREATE UNIQUE INDEX payments_external_txn_once ON dcab.payments (method, upper(external_txn_id))
  WHERE external_txn_id IS NOT NULL AND status <> 'rejected';
CREATE UNIQUE INDEX payments_one_posted_per_invoice ON dcab.payments (invoice_id)
  WHERE status = 'posted';
CREATE TRIGGER payments_set_updated_at BEFORE UPDATE ON dcab.payments
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

CREATE FUNCTION dcab.payments_post() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE inv_status text; inv_total bigint;
BEGIN
  IF TG_OP = 'UPDATE' AND OLD.status = 'posted' THEN
    RAISE EXCEPTION 'posted payment cannot change' USING ERRCODE = 'restrict_violation';
  END IF;
  IF NEW.status = 'posted' THEN
    SELECT status, total_poisha INTO inv_status, inv_total
    FROM dcab.invoices WHERE id = NEW.invoice_id FOR UPDATE;
    IF inv_status IS DISTINCT FROM 'open' THEN
      RAISE EXCEPTION 'invoice is not open' USING ERRCODE = 'restrict_violation';
    END IF;
    IF NEW.amount_poisha <> inv_total THEN
      RAISE EXCEPTION 'payment amount must equal invoice total' USING ERRCODE = 'check_violation';
    END IF;
    UPDATE dcab.invoices SET status = 'paid', paid_at = NEW.posted_at WHERE id = NEW.invoice_id;
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER payments_post BEFORE INSERT OR UPDATE ON dcab.payments
  FOR EACH ROW EXECUTE PROCEDURE dcab.payments_post();

-- 3. refunds -------------------------------------------------------------------
CREATE TABLE dcab.refunds (
  id             uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  payment_id     uuid NOT NULL REFERENCES dcab.payments (id) ON DELETE RESTRICT,
  amount_poisha  bigint NOT NULL CONSTRAINT refunds_amount_positive CHECK (amount_poisha > 0),
  reason         text NOT NULL CONSTRAINT refunds_reason_length CHECK (char_length(reason) BETWEEN 3 AND 500),
  method         text NOT NULL CONSTRAINT refunds_method_valid CHECK (method IN (
                   'sslcommerz', 'bkash', 'nagad', 'rocket', 'bank', 'cash')),
  reference      text NULL CONSTRAINT refunds_reference_length CHECK (char_length(reference) <= 100),
  approved_by    uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  approved_at    timestamptz NOT NULL DEFAULT now(),
  created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX refunds_payment_id_idx ON dcab.refunds (payment_id);
CREATE INDEX refunds_approved_by_idx ON dcab.refunds (approved_by);

CREATE FUNCTION dcab.refunds_check() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE p_status text; p_amount bigint; done bigint;
BEGIN
  SELECT status, amount_poisha INTO p_status, p_amount FROM dcab.payments WHERE id = NEW.payment_id FOR UPDATE;
  IF p_status IS DISTINCT FROM 'posted' THEN
    RAISE EXCEPTION 'payment is not posted' USING ERRCODE = 'restrict_violation';
  END IF;
  SELECT COALESCE(sum(amount_poisha), 0) INTO done FROM dcab.refunds WHERE payment_id = NEW.payment_id;
  IF done + NEW.amount_poisha > p_amount THEN
    RAISE EXCEPTION 'refund exceeds payment' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER refunds_check BEFORE INSERT ON dcab.refunds
  FOR EACH ROW EXECUTE PROCEDURE dcab.refunds_check();

CREATE FUNCTION dcab.refunds_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'refunds is append-only' USING ERRCODE = 'restrict_violation';
END
$$;
CREATE TRIGGER refunds_append_only BEFORE UPDATE OR DELETE ON dcab.refunds
  FOR EACH ROW EXECUTE PROCEDURE dcab.refunds_append_only();

-- 4. gateway_events --------------------------------------------------------------
CREATE TABLE dcab.gateway_events (
  id              uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  provider        text NOT NULL DEFAULT 'sslcommerz' CONSTRAINT gateway_events_provider_valid CHECK (provider IN ('sslcommerz')),
  kind            text NOT NULL CONSTRAINT gateway_events_kind_valid CHECK (kind IN (
                    'ipn', 'validation', 'redirect_success', 'redirect_fail', 'redirect_cancel')),
  tran_id         text NULL CONSTRAINT gateway_events_tran_id_length CHECK (char_length(tran_id) <= 64),
  val_id          text NULL CONSTRAINT gateway_events_val_id_length CHECK (char_length(val_id) <= 100),
  payload         jsonb NOT NULL CONSTRAINT gateway_events_payload_object CHECK (jsonb_typeof(payload) = 'object'),
  payload_sha256  text NOT NULL CONSTRAINT gateway_events_payload_sha256_hex CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
  remote_ip       inet NULL,
  received_at     timestamptz NOT NULL DEFAULT now(),
  result          text NOT NULL DEFAULT 'pending' CONSTRAINT gateway_events_result_valid CHECK (result IN (
                    'pending', 'applied', 'duplicate', 'rejected', 'error')),
  processed_at    timestamptz NULL,
  payment_id      uuid NULL REFERENCES dcab.payments (id) ON DELETE RESTRICT,
  note            text NULL CONSTRAINT gateway_events_note_length CHECK (char_length(note) <= 500),
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT gateway_events_payload_sha256_key UNIQUE (payload_sha256),
  CONSTRAINT gateway_events_processed_consistent CHECK ((result = 'pending') = (processed_at IS NULL))
);
CREATE INDEX gateway_events_tran_id_idx ON dcab.gateway_events (tran_id);
CREATE INDEX gateway_events_result_idx ON dcab.gateway_events (result, received_at);
CREATE INDEX gateway_events_payment_id_idx ON dcab.gateway_events (payment_id);
CREATE TRIGGER gateway_events_set_updated_at BEFORE UPDATE ON dcab.gateway_events
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

CREATE FUNCTION dcab.gateway_events_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' OR OLD.processed_at IS NOT NULL
     OR NEW.provider IS DISTINCT FROM OLD.provider OR NEW.kind IS DISTINCT FROM OLD.kind
     OR NEW.tran_id IS DISTINCT FROM OLD.tran_id OR NEW.val_id IS DISTINCT FROM OLD.val_id
     OR NEW.payload IS DISTINCT FROM OLD.payload OR NEW.payload_sha256 IS DISTINCT FROM OLD.payload_sha256
     OR NEW.remote_ip IS DISTINCT FROM OLD.remote_ip OR NEW.received_at IS DISTINCT FROM OLD.received_at THEN
    RAISE EXCEPTION 'gateway_events is append-only' USING ERRCODE = 'restrict_violation';
  END IF;
  RETURN NEW;
END
$$;
CREATE TRIGGER gateway_events_append_only BEFORE UPDATE OR DELETE ON dcab.gateway_events
  FOR EACH ROW EXECUTE PROCEDURE dcab.gateway_events_append_only();

-- Guards (CLAUDE.md, specs/db/03c_owner_guards.md) and grants --------------------
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['invoices', 'payments', 'refunds', 'gateway_events'] LOOP
    EXECUTE format('CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
    EXECUTE format('CREATE TRIGGER _guard_owner_only BEFORE DELETE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
  END LOOP;
END
$$;

REVOKE ALL ON FUNCTION dcab.next_doc_no(text, text, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.invoices_guard() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.payments_post() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.refunds_check() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.refunds_append_only() FROM PUBLIC;
REVOKE ALL ON FUNCTION dcab.gateway_events_append_only() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION dcab.next_doc_no(text, text, integer) TO dcenter_app;
