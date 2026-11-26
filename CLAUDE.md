# DCAB - Data Center Association Bangladesh platform

## Layout
- `web/`   Next.js 16 site (dcaban.org). Read `web/AGENTS.md` before editing.
- `api/`   Python FastAPI + SQLAlchemy (api.dcaban.org), served through LiteSpeed/Passenger.
- `db/`    PostgreSQL migrations, SQL tests and the server-side db tool.
- `specs/` specifications; `plans/` implementation plans written from specs.
- `tools/` deploy scripts (cPanel API; the host has no SSH shell).

## Hosting facts (shared cPanel host, CloudLinux, LiteSpeed)
- PostgreSQL **10.23**, no contrib extensions (no pgcrypto, citext, uuid-ossp).
  Use `dcab.gen_random_uuid()` from 0001; store emails as `text` with a unique
  index on `lower(email)` instead of citext.
- PostgreSQL listens on localhost only. Migrations and tests run on the server via
  `bash db/migrate.sh` and `bash db/tests/run_tests.sh <dir>` from this PC.
- cPanel prefixes names with `dcenter_`:
  - spec `dcab_migrator` = `dcenter_migrator` (owns every object in schema dcab)
  - spec `dcab_app`      = `dcenter_app` (runtime role used by the API)
  - spec `dcab_staging`  = `dcenter_staging` (tests run here only)
  - live database        = `dcenter_dcab` (migrate with `--live`, after staging passes)
- Server credentials live in `~/.dcab_db.json` (mode 600) and `D:\DCAB\.deploy.env`.
  Never print, commit or copy them anywhere else.
- NEVER delete `public_html/dcaban-bimi.svg` or the mailbox `dmarc@dcaban.org`.

## Database conventions
- All application tables live in schema `dcab`, owned by `dcenter_migrator`.
- Every table: `id uuid primary key default dcab.gen_random_uuid()`,
  `created_at timestamptz not null default now()`; tables whose rows can change
  also have `updated_at timestamptz not null default now()` maintained by a
  `BEFORE UPDATE` trigger calling `dcab.set_updated_at()`.
- Status/role style columns are `text` + `CHECK (... in (...))`, not enums.
- Every foreign key column is the first column of an index (test 00_common/t01).
- `dcenter_app` gets SELECT, INSERT, UPDATE on new tables by default privileges;
  DELETE only where a spec says so. Never TRUNCATE.
- cPanel keeps re-granting ALL on tables to its group role (which `dcenter_app`
  belongs to), so grants alone do not hold. Every new dcab table's migration adds
  `_guard_truncate` (BEFORE TRUNCATE, statement) and, unless the spec lets the app
  DELETE, `_guard_owner_only` (BEFORE DELETE, statement), both calling
  `dcab.guard_owner_only()` (specs/db/03c_owner_guards.md; test 00_common/t02).
- Migrations: `db/migrations/NNNN_name.sql`, plain ASCII, LF, no BOM, no
  BEGIN/COMMIT inside (the runner wraps each file in one transaction).
  Applied migrations are never edited: the runner checks sha256 checksums.
  Changes go in a new migration.
- Tests: `db/tests/<NN_name>/tNN_*.sql`; first line `-- run_as: app` or
  `-- run_as: migrator`; every write between BEGIN and ROLLBACK; print
  `OK tNN ...` with RAISE NOTICE on success; RAISE EXCEPTION naming the test on
  failure.

## Workflow
spec -> plan -> review -> write files -> migrate staging -> run tests -> commit
-> migrate live. Do not push without being asked.
