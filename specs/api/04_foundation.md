# BE-01 (guide) Backend foundation - as built on this host

The owner's backend guide step 1 ("FastAPI foundation", backend/ on a VPS with
uvicorn on 127.0.0.1) arrived after the API was already live on cPanel. Its
requirements were added to the existing API in api/. Host adaptations are in
CLAUDE.md ("Backend host adaptations"); the guide's own text is the source of
the rules below.

Scope
- CLAUDE.md: the guide's "Backend rules" section verbatim + host adaptations.
- api/app/core/: errors.py, request_id.py, logging.py, money.py, timeutil.py
- api/app/db.py: connection guard and session settings
- api/app/health.py: /api/health, /api/health/db, /v1/health
- api/app/main.py: wiring (version 0.5.0)
- api/tests/test_foundation.py (11 tests); test_settings.py reads the new
  error shape; run_server_tests.py sets DCAB_ENV/DCAB_EXPECTED_DB/DCAB_APP_ROLE
- tools/deploy_api.py: DCAB_ENV=production, DCAB_EXPECTED_DB, DCAB_APP_ROLE
- web/src/lib/api.ts: reads error.message (website redeployed)
Not done (does not exist on this host): backend/ folder, uvicorn, run_dev.sh,
psycopg_pool, pydantic-settings, nginx, ss checks, .env.example. Settings come
from the cPanel Python app's environment (set by deploy_api.py --env).

Contract
1. Settings: PG_DB, PG_USER, PG_PASS required (start-up names the missing
   variable, never a value); DCAB_ENV (staging|production), DCAB_EXPECTED_DB,
   DCAB_APP_ROLE; LOG_LEVEL default INFO. No URL or password is printed.
2. Database: one SQLAlchemy pool. Every new connection: timezone UTC,
   statement_timeout 15s, application_name dcab-api, search_path dcab; then
   SELECT current_database(), current_user, current_schema() must equal
   DCAB_EXPECTED_DB, DCAB_APP_ROLE, dcab, or the connection is closed and
   refused (WrongDatabase; log names database and user only).
3. Errors: every error is {"error": {"code", "message", "details",
   "request_id"}}. AppError(code, message, status, details); validation ->
   422 validation_error with details.fields [{field, message}]; HTTP errors
   -> not_authenticated/forbidden/not_found/method_not_allowed/conflict/
   locked/too_many_requests...; anything else -> 500 internal_error "Something
   went wrong. Please try again." with no exception text (stack in the log).
4. X-Request-ID: kept if a valid uuid, else a new uuid4; returned on every
   response (also the safe 500) and in every log line; exposed to browsers.
5. Logging: JSON lines on stdout: time (UTC ISO), level, logger, message,
   request_id; per request method, path (no query string), status,
   duration_ms. Keys like password/token/secret/cookie/authorization/
   database_url/api_key/store_pass, connection strings with credentials,
   bearer tokens and argon2 hashes are replaced by "[redacted]".
6. Routes: GET /api/health {"status":"ok","env"}; GET /api/health/db
   {"status":"ok","database":"ok","latest_migration"} from
   dcab_meta.schema_migrations, 503 database_unavailable on error; unknown
   path 404 not_found. /v1/health kept.
7. Money helper format_taka(poisha) -> "৳2,000" / "৳2,500.50" / "৳0.05",
   TypeError for float or bool, ValueError for negative. Time helpers DHAKA,
   now_utc(), to_dhaka() (refuses naive datetimes), dhaka_year().

Tests (11): health; health/db latest migration = newest file in
db/migrations; 404 shape; safe 500 without exception text and with matching
request id; AppError and validation shapes; existing endpoints use the shape;
request id kept/replaced/carried by errors; log redaction (password, token,
postgresql://user:pw@..., bearer); money; time; identity guard rejects other
database, migrator role, wrong schema.

Acceptance: python tools/test_api.py -> 47 passed; live /api/health/db shows
0014_integration_settings.sql (so live connections pass the guard); live
unknown path returns the error shape with X-Request-ID.
