# DB-02 Users, staff roles, sessions and audit log

Host adaptations (added 2026-11-25; these override the text below)
The host runs PostgreSQL 10.23 with no extensions and cPanel-prefixed names
(see CLAUDE.md). Rules and tests keep their meaning; only these details change:
- users.email is text, not citext. Case-insensitive uniqueness comes from the
  unique index users_email_lower_key on lower(email); login looks up
  lower(email) = lower($1). t01 expects data type text for email.
- id defaults use dcab.gen_random_uuid() (from 0001), not gen_random_uuid().
- dcab_migrator = dcenter_migrator, dcab_app = dcenter_app,
  dcab_staging = dcenter_staging. The migration names the dcenter_ roles.
- auth_tokens gets a plain index on user_id as well as the partial
  (user_id, purpose) index, so cascading deletes are indexed.
- audit_logs also has a BEFORE TRUNCATE trigger with the same append-only
  error, so history cannot be emptied by accident either.
- "bash db/migrate.sh" targets staging; the live database is migrated with
  "bash db/migrate.sh --live" after the staging tests pass.

Purpose
Give the platform one place to store every person who signs in (members and
staff), their login sessions and one-time tokens, and a tamper-proof audit log
of who did what. The backend (built later) uses these tables for login, the
admin portal's "User and staff management" module and its "Audit logs" screen.

Scope
Exactly these files, nothing else:
- db/migrations/0002_users_auth_audit.sql   four new tables, their indexes,
                                            triggers and grants.
- db/tests/02_users_auth_audit/t01..t09.sql nine SQL tests (section Tests).
- db/tests/00_common/t01_fk_indexes.sql     one reusable test that every
                                            foreign key in schema dcab has an
                                            index; later steps reuse it.
No change to 0001 or any DB-01 file. No member, committee, payment or website
tables. No seed data and no user rows in the migration. No password hashing in
SQL: the backend hashes passwords; the database only stores the hash.

Contract
All tables live in schema dcab, are owned by dcab_migrator, and follow
CLAUDE.md (uuid id, created_at, updated_at with dcab.set_updated_at() where the
row can change).

1. users  (everyone who can sign in)
   id               uuid PK default gen_random_uuid()
   email            citext NOT NULL UNIQUE, CHECK matches
                    '^[^@\s]+@[^@\s]+\.[^@\s]+$'
   phone            text NULL UNIQUE, CHECK matches '^\+8801[3-9][0-9]{8}$'
   full_name        text NOT NULL, CHECK length between 2 and 120
   password_hash    text NOT NULL, CHECK starts with '$argon2id$'
   role             text NOT NULL DEFAULT 'member', CHECK in
                    (member, content_editor, finance, admin, super_admin)
   status           text NOT NULL DEFAULT 'pending_verification', CHECK in
                    (pending_verification, active, suspended, archived)
   email_verified_at   timestamptz NULL
   last_login_at       timestamptz NULL
   failed_login_count  integer NOT NULL DEFAULT 0, CHECK >= 0
   locked_until        timestamptz NULL
   password_changed_at timestamptz NULL
   archived_at         timestamptz NULL
   created_at, updated_at (trigger)
   CHECK ((status = 'archived') = (archived_at IS NOT NULL))
   Indexes: role, status.

2. user_sessions  (one row per signed-in browser)
   id            uuid PK
   user_id       uuid NOT NULL FK users(id) ON DELETE CASCADE, indexed
   token_hash    text NOT NULL UNIQUE, CHECK 64 lower-case hex characters
                 (sha256 of the session token; the token itself is never
                 stored)
   expires_at    timestamptz NOT NULL
   last_seen_at  timestamptz NULL
   revoked_at    timestamptz NULL
   ip            inet NULL
   user_agent    text NULL, CHECK length <= 500
   created_at, updated_at (trigger)
   CHECK (expires_at > created_at)
   Index: expires_at.

3. auth_tokens  (one-time links: verify email, reset password)
   id          uuid PK
   user_id     uuid NOT NULL FK users(id) ON DELETE CASCADE, indexed
   purpose     text NOT NULL, CHECK in (verify_email, reset_password)
   token_hash  text NOT NULL UNIQUE, CHECK 64 lower-case hex characters
   expires_at  timestamptz NOT NULL
   used_at     timestamptz NULL
   created_at
   CHECK (expires_at > created_at)
   Index: (user_id, purpose) where used_at IS NULL.

4. audit_logs  (append-only history)
   id             uuid PK
   occurred_at    timestamptz NOT NULL DEFAULT now()
   actor_user_id  uuid NULL FK users(id) ON DELETE RESTRICT, indexed
                  (NULL means the system did it)
   actor_role     text NULL, same CHECK list as users.role
   action         text NOT NULL, CHECK matches '^[a-z_]+\.[a-z_]+$'
                  (for example member.approved, payment.reversed)
   entity_type    text NULL, CHECK matches '^[a-z_]+$'
   entity_id      uuid NULL
   summary        text NOT NULL, CHECK length between 1 and 500
   details        jsonb NOT NULL DEFAULT '{}'::jsonb
   ip             inet NULL
   created_at
   Indexes: occurred_at DESC, (entity_type, entity_id), action.

Grants (in the migration, after the tables)
- users:          dcab_app SELECT, INSERT, UPDATE (from default privileges).
- user_sessions:  dcab_app also gets DELETE (expired sessions are cleaned up).
- auth_tokens:    dcab_app also gets DELETE (used and expired tokens).
- audit_logs:     REVOKE UPDATE FROM dcab_app; dcab_app keeps SELECT, INSERT.
- Trigger dcab.audit_logs_block_change() BEFORE UPDATE OR DELETE ON audit_logs
  raises an error 'audit_logs is append-only', so not even dcab_migrator can
  change history by accident.

Functional rules
- One account per email address, whatever the letter case
  (Tahmina@X.com and tahmina@x.com are the same).
- A phone number, if given, belongs to one account only.
- An account is archived, never deleted: status archived always has
  archived_at, and archived_at is only set when status is archived.
- dcab_app cannot DELETE or TRUNCATE users or audit_logs.
- Sessions and tokens are stored only as sha256 hashes, never as the raw value.
- The values of role and status are exactly the lists above; the backend's
  TypeScript and Python types will use the same values.
- No user row is created by a migration. The first super_admin is created
  later by a backend command (backend step), not by SQL.

Edge cases
- Email with spaces, no @ or no dot after @: rejected by CHECK.
- Phone like 01712345678 (no +880) or +8801212345678 (operator digit 2):
  rejected; the backend normalises numbers to +8801XXXXXXXXX before saving.
- A password_hash in another format (bcrypt, plain text): rejected by CHECK.
- Session with expires_at equal to or before created_at: rejected.
- Deleting a user (only possible as dcab_migrator, by hand) removes that
  user's sessions and tokens, but is blocked if the user appears in
  audit_logs, because history must keep its actor.
- Updating or deleting an audit_logs row, as any role: error.

Non-functional rules
- Additive only: four new tables, no change to anything from DB-01.
- Applied only by db/migrate.sh, which backs up first, inside one transaction
  with the 5s lock and 60s statement timeouts.
- Login lookup by email, session lookup by token_hash, and the admin audit log
  screen (newest first, filter by entity) must use an index, with 5,000 users,
  100,000 sessions and 1,000,000 audit rows in mind.
- Plain ASCII, LF line endings, no byte-order mark.

Tests (db/tests/02_users_auth_audit)
First line of each file is "-- run_as: app" or "-- run_as: migrator". Each
prints OK and its name when it passes, raises an error naming the test when it
fails, and wraps every write in BEGIN ... ROLLBACK so nothing is left behind.
- t01 (app)      the four tables exist with exactly the columns in the
                 Contract (names and types), no more, no less.
- t02 (app)      inserting two users whose emails differ only in case fails
                 with unique_violation; same for two users with one phone.
- t03 (app)      CHECKs reject: role 'owner', status 'deleted', phone
                 '01712345678', email 'no-at-sign', password_hash 'plain',
                 full_name 'A', status archived without archived_at.
- t04 (app)      users.updated_at changes on UPDATE (set both timestamps to
                 2000-01-01 first) and created_at does not.
- t05 (app)      user_sessions: duplicate token_hash fails; token_hash 'abc'
                 fails; expires_at before created_at fails; dcab_app can
                 DELETE one session by id.
- t06 (app)      dcab_app gets insufficient_privilege on DELETE from users,
                 TRUNCATE users, DELETE from audit_logs, UPDATE audit_logs.
- t07 (app)      dcab_app can INSERT an audit_logs row with a NULL actor, and
                 an action 'Member Approved' is rejected.
- t08 (migrator) as dcab_migrator, UPDATE and DELETE on an audit_logs row both
                 fail with 'audit_logs is append-only'; deleting a user who is
                 an audit actor fails with foreign_key_violation; deleting a
                 user with sessions removes the sessions.
- t09 (app)      EXPLAIN (no ANALYZE) of: login by email, session by
                 token_hash, audit_logs newest 50 for one entity - each plan
                 names an index of that table (checked with enable_seqscan
                 off).
- 00_common/t01_fk_indexes (app) every foreign key column in schema dcab is
                 the first column of some index.
Regression: db/tests/01_foundation must still pass.

Acceptance criteria
- bash db/migrate.sh --dry-run shows 0001 applied and 0002 pending, changes
  nothing.
- bash db/migrate.sh writes a backup, applies 0002, and the ledger has two
  rows. A second run reports applied 0, already applied 2.
- run_tests.sh passes for 00_common (1), 01_foundation (6) and
  02_users_auth_audit (9).
- No user rows exist in dcab_staging after the tests.
- 0001_foundation.sql is unchanged (the runner's checksum check passes).

Assumptions
- DB-01 is applied and committed; dcab.set_updated_at() exists.
- One role per account is enough for now; super_admin covers people who need
  everything. If a person needs two staff roles later, that is a new spec.
- Passwords are hashed with argon2id by the backend.
- Session and token lifetimes (for example 7 days, 1 hour) are backend
  settings, not database rules.
