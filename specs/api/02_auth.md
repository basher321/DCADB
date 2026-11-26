# BE-02 Accounts: registration, email verification, sessions, passwords

Purpose
Let members and staff create accounts, confirm their email, sign in and out,
and reset or change their password, on the DB-02 tables (users, user_sessions,
auth_tokens, audit_logs). Later API steps protect their endpoints with
current_user / require_roles from api/app/auth.py.

Scope
- api/app/auth.py (router /v1/auth), api/app/main.py (router, Origin guard,
  CORS limited to our methods/headers, version 0.3.0)
- api/requirements.txt + argon2-cffi
- tools/deploy_api.py: production env SITE_URL, MEDIA_BASE_URL,
  SESSION_COOKIE_DOMAIN=.dcaban.org, SESSION_COOKIE_SECURE=1
- api/tests/test_auth.py (13 tests); run_server_tests.py uses plain-http cookies
No database change.

Rules
- Passwords: 10..128 characters, stored as argon2id (t=3, 64 MiB, p=4);
  rehashed on login if parameters change. Never logged or returned.
- Register: creates a member account in pending_verification, queues a
  verification email (link valid 48 h). Same reply whether or not the email
  is already registered (no account discovery). A mobile number already used
  by another account is refused (409). Phones normalised to +8801XXXXXXXXX.
- One-time links: 32 random bytes (base64url) in the emailed link only; the
  database stores the sha256; a link works once and before it expires.
- Login: unknown email costs the same hashing time as a real one. 5 wrong
  passwords lock the account for 15 minutes (423), even for the right password.
  pending_verification -> 403 "confirm your email"; suspended/archived -> 403.
- Session: 32 random bytes in cookie dcab_session (HttpOnly, Secure,
  SameSite=Lax, Domain .dcaban.org, 7 days); sha256 stored; last_seen_at
  refreshed at most every 5 minutes. "Authorization: Bearer <token>" also
  accepted for non-browser clients.
- Logout revokes the session. Password reset (link valid 60 min, at most 3
  per hour) revokes every session; password change revokes the others.
- Forgot password: same reply whether or not the account exists.
- Every POST/PUT/PATCH/DELETE carrying an Origin header must come from
  CORS_ORIGINS (403 otherwise): cross-site request forgery guard on top of
  SameSite=Lax.
- Audit log: auth.register, auth.login, auth.login_failed, auth.logout,
  auth.password_reset_requested, auth.password_reset, auth.password_changed
  (with IP).
- Emails are queued in outbound_messages (status queued); sending them needs
  a mail account (next step).

Endpoints: POST /v1/auth/register, /verify-email, /login, /logout,
/password/forgot, /password/reset, /password/change; GET /v1/auth/me
(user plus member summary).

Tests (13, on staging, rolled back): pending user + hashed password + queued
email + only the hash stored; same reply for an existing email; validation;
unverified cannot sign in; link works once; login/me/logout with cookie flags
and audit rows; wrong password count and lockout; sample accounts cannot sign
in; suspended refused; forgot/reset revokes sessions and changes the
password; change keeps this session; foreign Origin refused; bearer token.

Acceptance: python tools/test_api.py -> 30 passed (BE-01 17 + BE-02 13).
