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

Backend rules (backend/)
- Python 3.11 or newer, FastAPI, Uvicorn, psycopg 3 with psycopg_pool,
  Pydantic v2 and pydantic-settings. Plain SQL with parameters ($1 style is
  not used; use psycopg %(name)s or %s placeholders). No ORM.
- Exact package versions are pinned in backend/requirements.txt. A new
  package needs its own line in the spec's Scope.
- Packages are installed only into backend/.venv, never system-wide.
- The backend connects only with APP_DATABASE_URL as dcab_app. It never uses
  MIGRATOR_DATABASE_URL and never runs DDL.
- On start-up the app checks current_database() equals DCAB_EXPECTED_DB and
  current_user is dcab_app, and refuses to start otherwise.
- All routes live under /api/v1, except /api/health and /api/health/db.
- Every error response has the shape
  {"error": {"code": "<snake_case>", "message": "<plain sentence>",
  "details": <object or null>, "request_id": "<id>"}}.
- Every request gets an X-Request-ID (taken from the request if it is a
  valid uuid, otherwise new) that is returned and written in every log line.
- Logs are JSON lines on stdout. Never log a password, password hash, token,
  cookie, Authorization header, full request body of /auth routes, or any
  .env value.
- Each request uses one database connection from the pool through the
  get_conn dependency. Handlers never open their own connections. Writes
  happen inside conn.transaction().
- Money stays integer poisha end to end. JSON fields for money end in
  _poisha and are integers.
- Timestamps in JSON are ISO 8601 with offset. Dates shown to people use
  Asia/Dhaka.
- Request and response bodies are Pydantic models with extra fields
  forbidden. Fixed sets are Literal types with exactly the SQL CHECK values.
- Every change made by staff writes an audit_logs row in the same
  transaction.
- Tests use pytest and httpx. Each test runs inside one database transaction
  that is rolled back at the end, by overriding get_conn. Tests never leave
  rows behind and never use sample data as their only proof.
- The development server listens only on 127.0.0.1. Never bind 0.0.0.0, open
  a port in the firewall, or change nginx until the deployment spec says so.

Backend host adaptations (these override the backend rules above on this host)
- The API lives in api/ (not backend/) and is served by cPanel's Python app
  (Passenger + a2wsgi) at https://api.dcaban.org; there is no SSH, uvicorn
  port, nginx or firewall to manage. Packages go into the app's own
  virtualenv via tools/deploy_api.py --pip, never system-wide.
- Database access is SQLAlchemy Core with text() and :name parameters (no
  ORM models), one Session per request through get_db (the get_conn role).
  The role is dcenter_app; the expected database is DCAB_EXPECTED_DB
  (dcenter_dcab live, dcenter_staging in tests). Every new connection is
  checked and refused if database, user or schema differ.
- Routes are /v1/... (already used by the live website); /api/health and
  /api/health/db exist as the spec names them, /v1/health stays.
- Tests run on the server against dcenter_staging with
  python tools/test_api.py; each test's transaction is rolled back.
