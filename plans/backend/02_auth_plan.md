# Plan: BE-02 Accounts and sign-in (specs/backend/02_auth.md)

Written 2026-11-26 from CLAUDE.md, specs/db/02_users_auth_audit.md,
specs/db/08_notifications_contact_settings.md, specs/api/04_foundation.md (the
as-built BE-01; the guide's specs/backend/01_foundation.md was never saved on
this host) and specs/backend/02_auth.md.

## 0. How the spec maps onto this host

The spec is written for backend/ on a VPS. CLAUDE.md "Backend host
adaptations" override it here, exactly as for BE-01:

| Spec says | Here |
|---|---|
| backend/ | api/ (cPanel Python app dcab_api, Passenger + a2wsgi) |
| routes /api/v1/auth/* | /v1/auth/* (the live website already calls these) |
| origin check on /api/v1 | every POST/PUT/PATCH/DELETE (as BE-01's middleware does today) |
| CORS_ALLOWED_ORIGINS | CORS_ORIGINS (existing setting) |
| conn / conn.transaction() | SQLAlchemy Session from get_db, text() with :name, one db.commit() per change |
| .env and .env.example | server env set by tools/deploy_api.py --env from D:\DCAB\.deploy.env; api/.env.example documents the names with dummy values |
| backend/.venv/bin/pytest | python tools/test_api.py (runs on the server against dcenter_staging) |
| citext email | text + unique index on lower(email); lookups use lower(email) = lower(:e) |
| outbound_messages payload / is_mandatory | not in DB-08; added by DB-11 (db/migrations/0015_outbox_payload.sql, already written, uncommitted) |

Already in the working tree from an earlier session (uncommitted): migration
0015 + its test + spec, api/app/core/security.py, api/app/core/ratelimit.py,
an edited api/app/auth.py and api/app/core/errors.py (AppError gets an
optional headers argument, needed for Retry-After). This plan reuses
security.py and ratelimit.py and splits auth.py into the spec's modules.

## 1. Files to create or change

Spec Scope (mapped to api/):

1. api/requirements.txt - replace `argon2-cffi>=23.1` and `cryptography>=42`
   with `argon2-cffi==25.1.0` and `cryptography==50.0.2`.
2. api/app/core/security.py (exists, adjust) - PasswordHasher() defaults
   (argon2id); hash_password, password_ok, needs_rehash;
   check_password_rules(password, email) -> AppError weak_password 422
   (10..128, not the email ignoring case, not one repeated character);
   normalise_email, normalise_phone (01XXXXXXXXX / +8801XXXXXXXXX ->
   +8801XXXXXXXXX); new_token() = secrets.token_urlsafe(32);
   token_hash() = sha256 hex; looks_like_token(); encrypt_link/decrypt_link
   with Fernet(OUTBOX_LINK_KEY) only (no fallback to APP_ENCRYPTION_KEY).
3. api/app/core/auth.py (new) - settings: SESSION_DAYS (default 7),
   OUTBOX_LINK_KEY and PUBLIC_BASE_URL (required when PG_DB is set: start-up
   fails naming the missing variable, never a value; a malformed Fernet key
   fails naming OUTBOX_LINK_KEY only), COOKIE_SECURE (default true),
   SESSION_COOKIE_DOMAIN (host: .dcaban.org so the cookie set by
   api.dcaban.org reaches dcaban.org). COOKIE = "dcab_session";
   set_session_cookie / clear_session_cookie; client_ip(request);
   CurrentUser model; optional_user (cookie only), require_user,
   current_user (alias kept for later steps), require_roles(*roles);
   origin_allowed(origin): True when origin is in CORS_ORIGINS or equals
   PUBLIC_BASE_URL; used by the middleware in main.py.
4. api/app/core/ratelimit.py (exists) - hit(bucket, key, limit, window)
   raising 429 too_many_requests with Retry-After; reset() for tests.
5. api/app/services/__init__.py (new, empty) and
   api/app/services/auth_service.py (new) - register, verify_email, login,
   logout, forgot_password, reset_password, change_password; all SQL as
   text() with :name parameters; each change and its audit row in one
   commit.
6. api/app/services/outbox.py (new) - queue_email(db, *, user_id, to,
   template, subject, body, link=None, mandatory=False): body contains the
   placeholder {link}; payload = {"link_enc": encrypt_link(link)}.
7. api/app/services/audit.py (new) - write_audit(db, action, summary,
   user_id=None, role=None, ip=None, details=None, entity_type="user",
   entity_id=<user_id>): same positional signature as today's
   app.auth.audit so settings_admin.py only changes its import line.
8. api/app/api/__init__.py (new, empty) and api/app/api/auth.py (new) -
   APIRouter(prefix="/v1/auth"); thin routes calling auth_service; rate
   limits; cookie set/clear; queues the mail background task as today.
9. api/app/schemas/__init__.py (new, empty) and api/app/schemas/auth.py
   (new) - RegisterIn, VerifyEmailIn, LoginIn, ForgotIn, ResetIn, ChangeIn
   (all extra="forbid"), UserOut, UserResponse {"user"}, MessageOut.
   Password fields are plain str (rules give weak_password, not
   validation_error). Literal types for role and status with exactly the
   SQL CHECK values.
10. api/app/cli.py (new) - `python -m app.cli create-super-admin --email E
    --name N` (section "First super admin").
11. api/tests/test_auth_register.py, test_auth_verify.py, test_auth_login.py,
    test_auth_session.py, test_auth_password.py, test_auth_roles.py,
    test_auth_misc.py (origin, rate limit, audit, cli, logging) - new.
12. api/.env.example (new) - SESSION_DAYS=7, OUTBOX_LINK_KEY=<dummy>,
    PUBLIC_BASE_URL=https://staging.dcab.example, COOKIE_SECURE=true, plus
    a comment that real values live in the server env, never here.
13. api/app/main.py (wiring) - include app.api.auth router instead of
    app.auth; the origin middleware calls core.auth.origin_allowed and
    answers 403 bad_origin.

Required by this host outside the spec's Scope (each is wiring or a fix the
change forces; listed so the review can approve or drop them):

14. api/app/auth.py - deleted (split into items 3, 5-9).
15. api/app/settings_admin.py - import line only:
    `from .core.auth import CurrentUser, client_ip, require_roles` and
    `from .services.audit import write_audit as audit`.
16. api/app/mailer.py - send_queued also selects payload; if the body holds
    {link} and payload has link_enc, the link is decrypted in memory and put
    into the body just before sending; it is never written back. A message
    whose link cannot be decrypted fails with last_error "link could not be
    decrypted". Without this, BE-03's live sending would mail the literal
    text {link}. (No new sending; existing sending keeps working.)
17. api/app/core/logging.py - SENSITIVE_KEY also matches link_enc and
    dcab_session (spec: "the BE-01 redaction filter covers the new field
    names"; new_password/current_password already match "password").
18. api/tests/conftest.py - autouse fixture calling ratelimit.reset() (all
    tests share one client IP); autouse fixture that replaces the
    after-response mail task with a no-op (otherwise TestClient runs it on
    its own connection and could send or update committed staging rows);
    fixtures make_user(db, role, status, password) and
    link_token(db, user_id, template) (section 5).
19. api/tests/test_auth.py - deleted (old BE-02 tests; replaced by item 11).
20. api/tests/run_server_tests.py - test env: OUTBOX_LINK_KEY (test-only
    Fernet key), PUBLIC_BASE_URL=https://dcaban.org, COOKIE_SECURE=0,
    SESSION_DAYS=7; drop SESSION_COOKIE_SECURE.
21. tools/deploy_api.py - env_vars: PUBLIC_BASE_URL=https://dcaban.org
    (replaces SITE_URL), COOKIE_SECURE=1 (replaces SESSION_COOKIE_SECURE),
    SESSION_DAYS=7, OUTBOX_LINK_KEY from .deploy.env.
22. api/jobs/create_admin.py and tools/create_admin.py - deleted. They
    print a working one-time admin link into the terminal of whoever runs
    them (Claude Code included), which the new rule forbids; app/cli.py
    replaces them.
23. web/src/lib/api.ts - getMe() returns body.user (the /me answer becomes
    {"user": ...}); Me type drops `member`. web/src/components/auth-forms.tsx
    - reset form sends new_password instead of password. Without these the
    live admin Settings page and reset page break once the API is deployed.

Not touched: any migration (0015 is DB-11's), membership, staff
management, nginx, other routes.

## 2. New packages

- argon2-cffi==25.1.0 - argon2id password hashing (PasswordHasher); the DB
  CHECK requires hashes starting $argon2id$. Already used by the old auth
  module unpinned; 25.1.0 is what api/.venv has.
- cryptography==50.0.2 - Fernet for link_enc (and already for BE-03's
  settings encryption). 50.0.2 is what api/.venv has.
Both were in requirements.txt as >= lines; this pins them. Step 6 confirms
the server venv versions; if they differ the pin decides.

## 3. Routes: SQL in order, transaction, responses

All in the request's Session (one connection). "commit" = db.commit();
any exception before it rolls everything back (get_db closes the session).

1. POST /v1/auth/register
   - rate limit register/IP 5 per 600 s -> 429.
   - Pydantic: email normalised (else 422 validation_error), phone
     normalised (else 422), full_name 2..120 (else 422), extra field 422.
   - check_password_rules -> 422 weak_password.
   - hash = hash_password(password) - always, so known and unknown emails
     take the same time.
   - if phone: SELECT 1 FROM users WHERE phone = :p -> 409 phone_taken
     (checked before the email lookup, so the answer never depends on the
     email).
   - SELECT id, status, full_name FROM users WHERE lower(email)=lower(:e).
   - new: INSERT users (email, phone, full_name, password_hash) RETURNING id;
     INSERT auth_tokens (verify_email, sha256, now()+24h); INSERT
     outbound_messages (template auth.verify_email, body with {link},
     payload {link_enc}, is_mandatory true); INSERT audit_logs
     user.registered; commit.
   - existing + pending_verification + no verify_email token created in the
     last 10 min: INSERT auth_tokens, INSERT outbound_messages, INSERT
     audit_logs user.verification_resent; commit.
   - otherwise nothing.
   - 201 {"message": "Check your email to confirm your account."} in every
     case; background task tries to send queued mail.
2. POST /v1/auth/verify-email {token}
   - token not token-shaped -> 400 invalid_token.
   - UPDATE auth_tokens SET used_at=now() WHERE token_hash=:h AND
     purpose='verify_email' AND used_at IS NULL AND expires_at>now()
     RETURNING user_id -> none: 400 invalid_token (rolled back).
   - UPDATE users SET email_verified_at=COALESCE(email_verified_at,now()),
     status=CASE WHEN status='pending_verification' THEN 'active' ELSE
     status END WHERE id=:id RETURNING role.
   - INSERT audit_logs user.email_verified; commit. 200 {"message"}.
3. POST /v1/auth/login {email, password}
   - rate limits login-ip 10/60 s, login-email 5/60 s -> 429 + Retry-After.
   - len(password) > 128 -> 422 weak_password (before any hashing).
   - SELECT ... FROM users WHERE lower(email)=lower(:e) FOR UPDATE.
   - none: verify against a dummy hash (same time), 401 invalid_credentials.
   - locked_until > now(): 423 account_locked, details.minutes_left; the
     password is not checked.
   - wrong password: UPDATE users SET failed_login_count = :n (or 0 and
     locked_until = now()+15 min at 5); INSERT audit_logs user.login_failed
     or user.locked; commit; 401 invalid_credentials "Email or password is
     incorrect.".
   - pending_verification: 403 email_not_verified; suspended/archived: 403
     account_disabled (no write).
   - success: if needs_rehash: UPDATE users SET password_hash; INSERT
     user_sessions (token_hash, now()+SESSION_DAYS, last_seen_at, ip,
     user_agent[:500]); UPDATE users SET failed_login_count=0,
     locked_until=NULL, last_login_at=now(); INSERT audit_logs user.login;
     commit; Set-Cookie; 200 {"user": UserOut}.
4. POST /v1/auth/logout
   - signed in: UPDATE user_sessions SET revoked_at=now() WHERE id=:sid;
     INSERT audit_logs user.logout; commit.
   - always: delete cookie; 200 {"message": "Signed out."}.
5. GET /v1/auth/me
   - current_user (below); 200 {"user": UserOut}; else 401 not_signed_in.
6. POST /v1/auth/password/forgot {email}
   - rate limit forgot/IP 5 per 600 s -> 429.
   - SELECT id, email, full_name, role FROM users WHERE
     lower(email)=lower(:e) AND status='active'.
   - found and no reset_password token in the last 10 min: INSERT
     auth_tokens (reset_password, now()+1h); INSERT outbound_messages
     (auth.reset_password, is_mandatory, link_enc of
     PUBLIC_BASE_URL/reset-password?token=...); INSERT audit_logs
     user.password_reset_requested; commit.
   - 202 {"message": "If an account uses this email, we have sent a link to
     reset the password."} in every case.
7. POST /v1/auth/password/reset {token, new_password}
   - token not token-shaped -> 400 invalid_token.
   - len(new_password) > 128 or < 10 -> 422 weak_password (before any DB
     work); SELECT u.email via the token to check "not the email".
   - UPDATE auth_tokens ... RETURNING user_id (as in verify, purpose
     reset_password) -> none: 400 invalid_token.
   - UPDATE users SET password_hash, password_changed_at=now(),
     failed_login_count=0, locked_until=NULL; UPDATE user_sessions SET
     revoked_at=now() WHERE user_id=:id AND revoked_at IS NULL; INSERT
     audit_logs user.password_reset; commit. 200 {"message"}.
8. POST /v1/auth/password/change {current_password, new_password}
   - require_user -> 401 not_signed_in.
   - SELECT ... FROM users WHERE id=:id FOR UPDATE.
   - locked -> 423 account_locked.
   - wrong current password: as login's wrong-password branch (counts
     toward the lock, commit), then 400 wrong_password.
   - check_password_rules -> 422 weak_password.
   - UPDATE users SET password_hash, password_changed_at=now(); UPDATE
     user_sessions SET revoked_at=now() WHERE user_id=:id AND revoked_at IS
     NULL AND id<>:current; INSERT audit_logs user.password_changed; commit.
     200 {"message"}.
Every route: origin middleware first (403 bad_origin); 422
validation_error for malformed bodies or extra fields; 500 internal_error
on anything unexpected.

current_user: cookie dcab_session -> token-shaped? -> SELECT s.id,
s.last_seen_at, u.* FROM user_sessions s JOIN users u ON u.id=s.user_id
WHERE s.token_hash=:h AND s.revoked_at IS NULL AND s.expires_at>now();
u.status must be active; if last_seen_at is NULL or older than 5 min:
UPDATE user_sessions SET last_seen_at=now(); commit.

## 4. Lockout with two wrong logins at once

Login and password change read the user row with SELECT ... FOR UPDATE.
The second request waits for the first to commit; under READ COMMITTED
PostgreSQL then re-reads the newest row version, so the second request
sees the count (or the lock) the first one wrote. At the 5th wrong
password exactly one request writes locked_until and the user.locked audit
row; a request that arrives after it sees locked_until in the future and
answers 423 without checking the password. The counter is never computed
from a stale value.

## 5. Tokens in tests without storing them readable

The database only has sha256 hashes (auth_tokens.token_hash) and the
Fernet-encrypted link (outbound_messages.payload->>'link_enc'). The test
fixture link_token(db, user_id, template) reads the newest outbox row for
that user and template inside the test's rolled-back transaction, decrypts
link_enc with the test-only OUTBOX_LINK_KEY set in run_server_tests.py,
takes the token from the query string, and asserts sha256(token) equals a
stored token_hash. The token exists only in the test's memory; the
transaction is rolled back, so even the encrypted row is gone afterwards.

## 6. Commands run later, what they change, what they touch

None of these runs in this step.

1. You add OUTBOX_LINK_KEY=<key> to D:\DCAB\.deploy.env yourself (key from
   `python -c "from cryptography.fernet import Fernet;
   print(Fernet.generate_key().decode())"` on this PC). Claude Code does not
   read the file. (Guide step 5; there is no /srv/dcab or .env on this
   host.)
2. `bash db/migrate.sh --dry-run` then `bash db/migrate.sh` - applies 0015
   to dcenter_staging (backup first). Touches: staging database.
3. `bash db/tests/run_tests.sh 11_outbox_payload` and
   `bash db/tests/run_tests.sh 08_notifications_contact_settings` (plus the
   other folders) - read-only tests on staging, rolled back.
4. `bash db/migrate.sh --live` - applies 0015 to dcenter_dcab (additive
   columns with defaults; the old API ignores them). Touches: live database.
5. `python tools/deploy_api.py --env --pip` - uploads api/ to
   /home/dcenter/dcab_api (the live API app on api.dcaban.org), writes the
   app env and ~/.dcab_api.env (mode 600), pip-installs requirements.txt
   into that app's virtualenv only, restarts the app. Touches: live API.
   (Guide step 6. There is no separate staging API app on this host, so
   the code goes live at this point.)
6. `python tools/test_api.py` - pytest on the server against
   dcenter_staging as dcenter_app; every test rolled back. Plus the five
   row counts before and after through db/tool (read-only SELECT count(*)).
   Touches: staging database only. (Guide step 7.)
7. `python tools/deploy_web.py` - rebuilds and uploads the website with
   items 23. Touches: live website public_html (never dcaban-bimi.svg).
8. git commit (no push).

## 7. Coverage of the spec

Functional rules
- Never readable: only sha256 of tokens in auth_tokens/user_sessions;
  argon2id hashes; links only as link_enc; bodies hold {link} (DB-11 CHECK
  refuses token= in a body); UserOut never has the hash; logs redact.
- Register/forgot never reveal: identical status and body; hash computed
  always; phone conflict checked before the email lookup.
- Several devices: one user_sessions row per login; logout revokes only
  its own row.
- Reset signs out everywhere: route 7 revokes all sessions.
- One audit row per event in the same commit: section 3.
- Emails only queued: outbox.py inserts; only existing BE-03 sending (item
  16) sends them.

Edge cases
- Email case: lower(email)=lower(:e) everywhere.
- Expired or used token: the UPDATE's WHERE excludes both -> invalid_token.
- Concurrent 5th wrong password: section 4.
- Suspended after sign-in: current_user requires status active.
- Foreign Origin on POST /login: middleware 403 bad_origin.
- Password over 128: 422 weak_password before hashing (login, register,
  reset, change).

Non-functional
- Login under 500 ms: one argon2 verify (+ one hash only when a rehash is
  needed), indexed lookups (DB-02 t09).
- No secrets in logs: item 17; test_auth_misc logging test.
- UTF-8/ASCII, LF, no BOM for every file written.

Tests (all inside the rolled-back db fixture; emails @test.invalid)
- register -> test_auth_register.py (201, pending, 64-hex hash not in the
  response, outbox template + link_enc decrypts to a matching token,
  duplicate same 201 and no new rows).
- verify -> test_auth_verify.py (activates, reuse invalid, expired invalid).
- login -> test_auth_login.py (HttpOnly cookie + session row, wrong
  password message = unknown email message, 5 wrong -> locked_until then
  423 after ratelimit.reset(), unverified 403, suspended 403, no
  password_hash in any response).
- me/logout -> test_auth_session.py.
- forgot/reset, change -> test_auth_password.py.
- roles -> test_auth_roles.py (a small FastAPI app with one route guarded
  by require_roles("finance"); member 403, finance 200, super_admin 200).
- origin, rate limit (11th login from one IP -> 429), audit (one row per
  action for registered, email_verified, login, locked, password_reset,
  password_changed), cli (subprocess with stdin /dev/null and PG_DB set to a
  database name that does not exist, so even a broken check could not write
  a row: non-zero exit, stderr says a terminal is needed, no user), logging
  (captured log lines of a login contain neither the password nor the
  cookie value) -> test_auth_misc.py.
- BE-01 and BE-03 tests still run (test_foundation, test_public,
  test_settings).

Acceptance criteria
- pytest passes, five counts unchanged: command 6.
- Manual check on a dev server at 127.0.0.1: not possible on this host
  (no shell, no dev server against staging). Replaced by the end-to-end
  test (register -> outbox row -> token from the fixture -> verify ->
  login -> /me -> logout) in test_auth_session.py; see Open question 2.
- You run create-super-admin and log in: see Open question 1.

## 8. Open questions

1. The host has no SSH shell or terminal, so `python -m app.cli
   create-super-admin` cannot be run interactively there (guide step 8). It
   is written as specified (refuses without a terminal). If a super admin
   already exists on live (the old create_admin tool may have made one),
   the command would refuse anyway. Does one exist, and is it enough?
2. Manual acceptance: instead of a dev server, you can register on
   https://dcaban.org/register with a real address after deploy and follow
   the emailed link (needs the mail account saved on the admin Settings
   page, BE-03). OK?
3. The pinned versions are those in api/.venv on this PC; step 6 checks the
   server venv.
4. Accepted by the spec, noted: the link format ?token= puts the one-time
   token in the website's access log and possibly a Referer when the
   verify/reset page is opened. It is single-use and short-lived (24 h /
   1 h) and the pages strip nothing today. A later change could move it to
   a #fragment (never sent to a server) if you want.
5. The CLI's terminal check stops scripts and the cPanel run-script
   runner, but a program that allocates a pseudo-terminal could pass it;
   the real protection is that Claude Code never runs it (and this host has
   no shell).
