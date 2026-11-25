# DB-01 Foundation: schema, roles, helpers, migration runner

Purpose
Prepare the PostgreSQL databases on the shared host so later steps can add
tables safely: one schema, two roles with clear powers, helper functions, a
migration runner with a ledger and backups, and a SQL test runner.

Written for this host (see CLAUDE.md "Hosting facts"): PostgreSQL 10.23 with no
extensions, localhost-only access, cPanel-prefixed names.

Scope
- db/server/dbtool.py          runs on the server: migrate, test, read-only sql.
- tools/remote_db.py           local side: uploads db/, runs dbtool.py remotely.
- db/migrate.sh                bash db/migrate.sh [--dry-run] [--live]
- db/tests/run_tests.sh        bash db/tests/run_tests.sh <dir>
- db/migrations/0001_foundation.sql
- db/tests/01_foundation/t01..t06.sql
- Server: role dcenter_migrator, database dcenter_staging (via cPanel),
  ~/.dcab_db.json (mode 600) holding both roles' credentials.

Contract
- Ledger dcab_meta.schema_migrations(filename text PK, checksum text sha256 hex,
  applied_at timestamptz, applied_by text), created by the runner, readable by
  dcenter_app, writable only by dcenter_migrator.
- 0001 creates schema dcab owned by dcenter_migrator; PUBLIC has no rights on
  it; dcenter_app has USAGE only (no CREATE).
- dcab.set_updated_at(): trigger function setting NEW.updated_at := now().
- dcab.gen_random_uuid(): returns a random version-4 uuid (stand-in for the
  pgcrypto function missing on PostgreSQL 10; the backend normally supplies
  ids from Python's uuid4).
- Default privileges: tables dcenter_migrator creates in dcab grant SELECT,
  INSERT, UPDATE to dcenter_app; sequences grant USAGE, SELECT.

Runner rules
- Default target is staging (dcenter_staging); --live targets dcenter_dcab.
- --dry-run lists applied/pending and changes nothing.
- A real run with pending files first writes a pg_dump -Fc backup to
  ~/dcab_backups (mode 600); if the backup fails nothing is applied.
- Each file runs in its own transaction with lock_timeout 5s and
  statement_timeout 60s, and is recorded in the ledger with its sha256.
- An applied file whose checksum changed, or a ledger row with no file, stops
  the run before anything is applied.
- With nothing pending it reports "applied 0, already applied N".
- Tests connect only to staging, as the role named on line 1 of each file.

Tests (db/tests/01_foundation)
- t01 (app)      schema dcab exists, owned by dcenter_migrator; app has USAGE
                 and not CREATE.
- t02 (app)      dcab.gen_random_uuid() gives 1000 distinct version-4 uuids.
- t03 (migrator) dcab.set_updated_at() updates updated_at on UPDATE.
- t04 (app)      ledger lists 0001_foundation.sql with a 64-hex checksum.
- t05 (migrator) a new table in dcab gives dcenter_app SELECT, INSERT, UPDATE
                 and not DELETE or TRUNCATE (default privileges).
- t06 (app)      dcenter_app cannot create a table in dcab or write the ledger.

Acceptance
- bash db/migrate.sh --dry-run shows 0001 pending; bash db/migrate.sh backs up
  and applies it; a second run reports applied 0, already applied 1.
- bash db/tests/run_tests.sh db/tests/01_foundation passes 6 of 6.
