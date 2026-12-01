-- DB-23 Chats between people in the database (specs/backend/17_chat.md), for BE-17.
-- Additive; applied by db/migrate.sh as dcenter_migrator inside one transaction.

-- 1. chats -----------------------------------------------------------------------------------------
CREATE TABLE dcab.chats (
  id               uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  kind             text NOT NULL CONSTRAINT chats_kind_valid CHECK (kind IN ('direct', 'group')),
  title            text NULL CONSTRAINT chats_title_length CHECK (char_length(title) BETWEEN 1 AND 80),
  direct_key       text NULL CONSTRAINT chats_direct_key_format
                   CHECK (direct_key ~ '^[0-9a-f-]{36}:[0-9a-f-]{36}$' AND split_part(direct_key, ':', 1) < split_part(direct_key, ':', 2)),
  created_by       uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  last_message_at  timestamptz NULL,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT chats_direct_has_key CHECK ((kind = 'direct') = (direct_key IS NOT NULL)),
  CONSTRAINT chats_group_has_title CHECK (kind = 'direct' OR title IS NOT NULL),
  CONSTRAINT chats_direct_key_key UNIQUE (direct_key)
);
CREATE INDEX chats_created_by_idx ON dcab.chats (created_by);
CREATE TRIGGER chats_set_updated_at BEFORE UPDATE ON dcab.chats
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 2. chat_participants (one row per person per chat; leaving sets left_at) --------------------------
CREATE TABLE dcab.chat_participants (
  id             uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  chat_id        uuid NOT NULL REFERENCES dcab.chats (id) ON DELETE RESTRICT,
  user_id        uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  role           text NOT NULL DEFAULT 'member' CONSTRAINT chat_participants_role_valid CHECK (role IN ('admin', 'member')),
  added_by       uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  joined_at      timestamptz NOT NULL DEFAULT now(),
  left_at        timestamptz NULL,
  last_read_at   timestamptz NULL,
  delivered_at   timestamptz NULL,
  cleared_at     timestamptz NULL,
  pinned_at      timestamptz NULL,
  archived_at    timestamptz NULL,
  muted          boolean NOT NULL DEFAULT false,
  typing_until   timestamptz NULL,
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT chat_participants_chat_user_key UNIQUE (chat_id, user_id)
);
CREATE INDEX chat_participants_user_id_idx ON dcab.chat_participants (user_id);
CREATE INDEX chat_participants_added_by_idx ON dcab.chat_participants (added_by);
CREATE TRIGGER chat_participants_set_updated_at BEFORE UPDATE ON dcab.chat_participants
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 3. chat_attachments (rows never change; files are never deleted by the app) ----------------------
CREATE TABLE dcab.chat_attachments (
  id            uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  uploaded_by   uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  storage_key   text NOT NULL CONSTRAINT chat_attachments_storage_key_format
                CHECK (storage_key ~ '^private/chat/[a-z0-9][a-z0-9/_.-]{0,280}$' AND strpos(storage_key, '..') = 0),
  kind          text NOT NULL CONSTRAINT chat_attachments_kind_valid CHECK (kind IN ('image', 'video', 'audio', 'voice', 'document')),
  content_type  text NOT NULL CONSTRAINT chat_attachments_content_type_valid CHECK (content_type IN (
                  'image/jpeg', 'image/png', 'image/webp', 'video/mp4', 'video/webm',
                  'audio/webm', 'audio/ogg', 'audio/mp4', 'audio/mpeg', 'audio/wav',
                  'application/pdf', 'text/plain', 'text/csv',
                  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                  'application/vnd.openxmlformats-officedocument.presentationml.presentation')),
  file_name     text NOT NULL CONSTRAINT chat_attachments_file_name_length CHECK (char_length(file_name) BETWEEN 1 AND 200),
  size_bytes    bigint NOT NULL CONSTRAINT chat_attachments_size_positive CHECK (size_bytes > 0),
  sha256        text NOT NULL CONSTRAINT chat_attachments_sha256_format CHECK (sha256 ~ '^[0-9a-f]{64}$'),
  width         integer NULL CONSTRAINT chat_attachments_width_positive CHECK (width > 0),
  height        integer NULL CONSTRAINT chat_attachments_height_positive CHECK (height > 0),
  created_at    timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT chat_attachments_storage_key_key UNIQUE (storage_key)
);
CREATE INDEX chat_attachments_uploaded_by_idx ON dcab.chat_attachments (uploaded_by);

-- 4. chat_messages ---------------------------------------------------------------------------------
CREATE TABLE dcab.chat_messages (
  id              uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  chat_id         uuid NOT NULL REFERENCES dcab.chats (id) ON DELETE RESTRICT,
  sender_user_id  uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  kind            text NOT NULL CONSTRAINT chat_messages_kind_valid CHECK (kind IN ('text', 'attachment', 'system')),
  body            text NULL CONSTRAINT chat_messages_body_length CHECK (char_length(body) BETWEEN 1 AND 4000),
  attachment_id   uuid NULL REFERENCES dcab.chat_attachments (id) ON DELETE RESTRICT,
  reply_to_id     uuid NULL REFERENCES dcab.chat_messages (id) ON DELETE RESTRICT,
  forwarded       boolean NOT NULL DEFAULT false,
  edited_at       timestamptz NULL,
  deleted_at      timestamptz NULL,
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT chat_messages_deleted_is_empty CHECK (deleted_at IS NULL OR (body IS NULL AND attachment_id IS NULL)),
  CONSTRAINT chat_messages_text_has_body CHECK (deleted_at IS NOT NULL OR kind <> 'text' OR body IS NOT NULL),
  CONSTRAINT chat_messages_system_has_body CHECK (kind <> 'system' OR body IS NOT NULL),
  CONSTRAINT chat_messages_attachment_has_file CHECK (deleted_at IS NOT NULL OR (kind = 'attachment') = (attachment_id IS NOT NULL))
);
CREATE INDEX chat_messages_chat_created_idx ON dcab.chat_messages (chat_id, created_at DESC, id);
CREATE INDEX chat_messages_chat_updated_idx ON dcab.chat_messages (chat_id, updated_at);
CREATE INDEX chat_messages_sender_user_id_idx ON dcab.chat_messages (sender_user_id);
CREATE INDEX chat_messages_attachment_id_idx ON dcab.chat_messages (attachment_id);
CREATE INDEX chat_messages_reply_to_id_idx ON dcab.chat_messages (reply_to_id);
CREATE TRIGGER chat_messages_set_updated_at BEFORE UPDATE ON dcab.chat_messages
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 5. chat_reactions (one per person per message; NULL emoji = removed) ------------------------------
CREATE TABLE dcab.chat_reactions (
  id          uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  message_id  uuid NOT NULL REFERENCES dcab.chat_messages (id) ON DELETE RESTRICT,
  user_id     uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  emoji       text NULL CONSTRAINT chat_reactions_emoji_length CHECK (char_length(emoji) BETWEEN 1 AND 16),
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT chat_reactions_message_user_key UNIQUE (message_id, user_id)
);
CREATE INDEX chat_reactions_user_id_idx ON dcab.chat_reactions (user_id);
CREATE TRIGGER chat_reactions_set_updated_at BEFORE UPDATE ON dcab.chat_reactions
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 6. chat_blocks -----------------------------------------------------------------------------------
CREATE TABLE dcab.chat_blocks (
  id               uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  blocker_user_id  uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  blocked_user_id  uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  is_active        boolean NOT NULL DEFAULT true,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT chat_blocks_not_self CHECK (blocker_user_id <> blocked_user_id),
  CONSTRAINT chat_blocks_pair_key UNIQUE (blocker_user_id, blocked_user_id)
);
CREATE INDEX chat_blocks_blocked_user_id_idx ON dcab.chat_blocks (blocked_user_id);
CREATE TRIGGER chat_blocks_set_updated_at BEFORE UPDATE ON dcab.chat_blocks
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 7. chat_presence (last time each person used the chat tool) --------------------------------------
CREATE TABLE dcab.chat_presence (
  id              uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  user_id         uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  last_active_at  timestamptz NOT NULL DEFAULT now(),
  created_at      timestamptz NOT NULL DEFAULT now(),
  updated_at      timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT chat_presence_user_id_key UNIQUE (user_id)
);
CREATE TRIGGER chat_presence_set_updated_at BEFORE UPDATE ON dcab.chat_presence
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- 8. Guards (CLAUDE.md, specs/db/03c_owner_guards.md): no TRUNCATE, no DELETE for the app ----------
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['chats', 'chat_participants', 'chat_attachments', 'chat_messages', 'chat_reactions',
                           'chat_blocks', 'chat_presence'] LOOP
    EXECUTE format('CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
    EXECUTE format('CREATE TRIGGER _guard_owner_only BEFORE DELETE ON dcab.%I '
                   'FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only()', t);
  END LOOP;
END
$$;

