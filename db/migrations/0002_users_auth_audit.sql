-- DB-02 Users, staff roles, sessions and audit log (specs/db/02_users_auth_audit.md).
-- Additive only. Applied by db/migrate.sh as dcenter_migrator inside one transaction.

-- 1. users: everyone who can sign in -----------------------------------------
CREATE TABLE dcab.users (
  id                  uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  email               text NOT NULL
                      CONSTRAINT users_email_format CHECK (email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
  phone               text NULL
                      CONSTRAINT users_phone_format CHECK (phone ~ '^\+8801[3-9][0-9]{8}$'),
  full_name           text NOT NULL
                      CONSTRAINT users_full_name_length CHECK (char_length(full_name) BETWEEN 2 AND 120),
  password_hash       text NOT NULL
                      CONSTRAINT users_password_hash_argon2id CHECK (password_hash LIKE '$argon2id$%'),
  role                text NOT NULL DEFAULT 'member'
                      CONSTRAINT users_role_valid CHECK (role IN ('member', 'content_editor', 'finance', 'admin', 'super_admin')),
  status              text NOT NULL DEFAULT 'pending_verification'
                      CONSTRAINT users_status_valid CHECK (status IN ('pending_verification', 'active', 'suspended', 'archived')),
  email_verified_at   timestamptz NULL,
  last_login_at       timestamptz NULL,
  failed_login_count  integer NOT NULL DEFAULT 0
                      CONSTRAINT users_failed_login_count_nonneg CHECK (failed_login_count >= 0),
  locked_until        timestamptz NULL,
  password_changed_at timestamptz NULL,
  archived_at         timestamptz NULL,
  created_at          timestamptz NOT NULL DEFAULT now(),
  updated_at          timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT users_archived_consistent CHECK ((status = 'archived') = (archived_at IS NOT NULL)),
  CONSTRAINT users_phone_key UNIQUE (phone)
);
-- One account per email whatever the letter case (stands in for citext).
CREATE UNIQUE INDEX users_email_lower_key ON dcab.users (lower(email));
CREATE INDEX users_role_idx ON dcab.users (role);
CREATE INDEX users_status_idx ON dcab.users (status);
CREATE TRIGGER users_set_updated_at BEFORE UPDATE ON dcab.users
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 2. user_sessions: one row per signed-in browser ---------------------------
CREATE TABLE dcab.user_sessions (
  id            uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  user_id       uuid NOT NULL REFERENCES dcab.users (id) ON DELETE CASCADE,
  token_hash    text NOT NULL
                CONSTRAINT user_sessions_token_hash_sha256 CHECK (token_hash ~ '^[0-9a-f]{64}$'),
  expires_at    timestamptz NOT NULL,
  last_seen_at  timestamptz NULL,
  revoked_at    timestamptz NULL,
  ip            inet NULL,
  user_agent    text NULL
                CONSTRAINT user_sessions_user_agent_length CHECK (char_length(user_agent) <= 500),
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT user_sessions_token_hash_key UNIQUE (token_hash),
  CONSTRAINT user_sessions_expiry_after_creation CHECK (expires_at > created_at)
);
CREATE INDEX user_sessions_user_id_idx ON dcab.user_sessions (user_id);
CREATE INDEX user_sessions_expires_at_idx ON dcab.user_sessions (expires_at);
CREATE TRIGGER user_sessions_set_updated_at BEFORE UPDATE ON dcab.user_sessions
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 3. auth_tokens: one-time links (verify email, reset password) -------------
CREATE TABLE dcab.auth_tokens (
  id          uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES dcab.users (id) ON DELETE CASCADE,
  purpose     text NOT NULL
              CONSTRAINT auth_tokens_purpose_valid CHECK (purpose IN ('verify_email', 'reset_password')),
  token_hash  text NOT NULL
              CONSTRAINT auth_tokens_token_hash_sha256 CHECK (token_hash ~ '^[0-9a-f]{64}$'),
  expires_at  timestamptz NOT NULL,
  used_at     timestamptz NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT auth_tokens_token_hash_key UNIQUE (token_hash),
  CONSTRAINT auth_tokens_expiry_after_creation CHECK (expires_at > created_at)
);
CREATE INDEX auth_tokens_user_id_idx ON dcab.auth_tokens (user_id);
CREATE INDEX auth_tokens_open_by_user_purpose_idx ON dcab.auth_tokens (user_id, purpose)
  WHERE used_at IS NULL;

-- 4. audit_logs: append-only history ----------------------------------------
CREATE TABLE dcab.audit_logs (
  id             uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  occurred_at    timestamptz NOT NULL DEFAULT now(),
  actor_user_id  uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  actor_role     text NULL
                 CONSTRAINT audit_logs_actor_role_valid CHECK (actor_role IN ('member', 'content_editor', 'finance', 'admin', 'super_admin')),
  action         text NOT NULL
                 CONSTRAINT audit_logs_action_format CHECK (action ~ '^[a-z_]+\.[a-z_]+$'),
  entity_type    text NULL
                 CONSTRAINT audit_logs_entity_type_format CHECK (entity_type ~ '^[a-z_]+$'),
  entity_id      uuid NULL,
  summary        text NOT NULL
                 CONSTRAINT audit_logs_summary_length CHECK (char_length(summary) BETWEEN 1 AND 500),
  details        jsonb NOT NULL DEFAULT '{}'::jsonb,
  ip             inet NULL,
  created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_logs_occurred_at_idx ON dcab.audit_logs (occurred_at DESC);
CREATE INDEX audit_logs_entity_idx ON dcab.audit_logs (entity_type, entity_id);
CREATE INDEX audit_logs_action_idx ON dcab.audit_logs (action);
CREATE INDEX audit_logs_actor_user_id_idx ON dcab.audit_logs (actor_user_id);

CREATE FUNCTION dcab.audit_logs_block_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit_logs is append-only' USING ERRCODE = 'restrict_violation';
END
$$;
REVOKE ALL ON FUNCTION dcab.audit_logs_block_change() FROM PUBLIC;
CREATE TRIGGER audit_logs_block_change BEFORE UPDATE OR DELETE ON dcab.audit_logs
  FOR EACH ROW EXECUTE PROCEDURE dcab.audit_logs_block_change();
CREATE TRIGGER audit_logs_block_truncate BEFORE TRUNCATE ON dcab.audit_logs
  FOR EACH STATEMENT EXECUTE PROCEDURE dcab.audit_logs_block_change();

-- Grants (default privileges from 0001 already give dcenter_app SELECT, INSERT, UPDATE)
GRANT DELETE ON dcab.user_sessions TO dcenter_app;
GRANT DELETE ON dcab.auth_tokens TO dcenter_app;
REVOKE UPDATE ON dcab.audit_logs FROM dcenter_app;
