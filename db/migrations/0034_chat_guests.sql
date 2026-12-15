-- DB-25 Chat guests (specs/backend/25_guest_chat.md): people who start chatting from the website's Chats
-- tab without logging in. Each guest is a users row plus one row here with the mobile number they typed.
-- Applied by db/migrate.sh as dcenter_migrator inside one transaction.

CREATE TABLE dcab.chat_guests (
  id          uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  phone       text NOT NULL CONSTRAINT chat_guests_phone_valid CHECK (phone ~ '^\+8801[3-9][0-9]{8}$'),
  ip          inet NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT chat_guests_user_id_key UNIQUE (user_id)
);

-- Guards (CLAUDE.md, specs/db/03c_owner_guards.md): no TRUNCATE, no DELETE for the app
CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab.chat_guests
  FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only();
CREATE TRIGGER _guard_owner_only BEFORE DELETE ON dcab.chat_guests
  FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only();
