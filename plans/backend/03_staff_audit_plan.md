# Plan: BE-03 Staff management and audit log (specs/backend/03_staff_audit.md)

Written 2026-11-26 from CLAUDE.md, specs/backend/02_auth.md and
specs/backend/03_staff_audit.md. Host mapping as in the BE-02 plan section 0:
backend/ -> api/, /api/v1/admin -> /v1/admin, tests through
python tools/test_api.py on dcenter_staging, Session + text() with :name.

## 1. Files

Spec Scope (mapped to api/):
1. api/app/core/pagination.py (new) - PageParams (page >= 1, limit range
   given by the route); offset(); encode_cursor(occurred_at, id) =
   urlsafe base64 of JSON {"t": iso8601 with offset, "id": uuid};
   decode_cursor(s) -> (datetime aware, UUID) or AppError 400 bad_cursor;
   like_contains(q) escaping \ % _ for ILIKE ... ESCAPE '\'.
2. api/app/services/staff_service.py (new) - list_users, get_user,
   invite_staff, change_role, set_status (suspend/restore/archive), unlock;
   one locking helper; every change and its audit row in one commit.
3. api/app/api/admin_users.py (new) - router prefix /v1/admin, routes 1-6,
   all Depends(require_roles("admin")).
4. api/app/api/admin_audit.py (new) - routes 7-8, require_roles("admin");
   GET only (no route can change the log).
5. api/app/schemas/admin_users.py (new) - InviteIn, RoleIn, ReasonIn
   (reason 5..300 after trimming, else 422 validation_error), UserAdminOut,
   UserList, UserDetail (UserAdminOut fields + recent_audit); Role, Status,
   InviteRole Literals with exactly the SQL CHECK values.
6. api/app/schemas/audit.py (new) - AuditActor, AuditItem, AuditPage.
7. api/tests/test_admin_users.py, api/tests/test_admin_audit.py (new).
8. api/app/main.py - include the two routers (wiring).
9. api/app/services/auth_service.py - reset_password also sets
   email_verified_at = COALESCE(email_verified_at, now()) and status active
   when the user was pending_verification (spec route 3 says this is in
   scope).

Needed on this host, outside the Scope list (flagged for review):
10. api/tests/conftest.py - fixture signed_in(role, status) that inserts a
    user and a session directly and returns (id, email, cookie header);
    no argon2 or login route, so the login rate limit is not involved.
11. web/src/app/set-password/page.tsx - the invite link points to
    /set-password, which the website does not have. One page that reuses
    the existing ResetForm (same API call /v1/auth/password/reset). Without
    it the invite link opens a 404.

No new packages. No database change.

## 2. Routes: SQL, locks, responses, audit

All routes: require_roles("admin") -> 401 not_signed_in / 403 forbidden.
Path ids are UUID (malformed -> 422 validation_error); unknown id -> 404
not_found. Body extra fields -> 422.

Locking helper lock_people(db, target_id, actor_id): one statement
  SELECT id, email, role, status, email_verified_at, ... FROM dcab.users
  WHERE role = 'super_admin' OR id IN (:target, :actor)
  ORDER BY id FOR UPDATE
The rows are locked in id order in every request, so two requests never
wait on each other in opposite order (no deadlock). After the lock the
values read are the newest committed ones (READ COMMITTED re-check).
From the locked rows: target (missing -> 404), actor (current role),
active_super_admins = ids with role super_admin and status active.

1. GET /users - SELECT count(*) and SELECT <UserAdminOut columns> FROM
   users WHERE (:q IS NULL OR email ILIKE :like ESCAPE '\' OR full_name
   ILIKE :like ESCAPE '\') AND (:role IS NULL OR role = :role) AND
   (:status IS NULL OR status = :status) ORDER BY created_at DESC, id DESC
   LIMIT :limit OFFSET :offset. 200 / 422 (q > 100, bad role/status,
   limit outside 1..100, page < 1). No lock, no audit.
2. GET /users/{id} - SELECT columns WHERE id; SELECT newest 20 audit_logs
   WHERE entity_type = 'user' AND entity_id = :id (index (entity_type,
   entity_id)) joined to the actor. 200 / 404.
3. POST /staff/invite - SELECT role FROM users WHERE id = :actor FOR SHARE
   (the actor's current role, not the one read at sign-in; review fix);
   role admin and actor not super_admin -> 403.
   SELECT id, role, status FROM users WHERE lower(email) = lower(:e) FOR
   UPDATE.
   - none: INSERT users (email, full_name, password_hash = argon2id of a
     random token, role, status pending_verification); INSERT auth_tokens
     (reset_password, now() + 72 h); INSERT outbound_messages
     (auth.staff_invite, is_mandatory, body with {link}, link_enc of
     PUBLIC_BASE_URL/set-password?token=...); INSERT audit_logs
     staff.invited {role}; commit; 201 UserAdminOut.
   - exists, status pending_verification and same staff role (a resend):
     INSERT auth_tokens, INSERT outbound_messages, INSERT audit_logs
     staff.invited {role, resent: true}; commit; 201. Old tokens are left to
     expire.
   - any other existing account: 409 email_exists.
4. PATCH /users/{id}/role - target == actor -> 400 cannot_change_self
   (before any lock). lock_people. Same role -> 200, nothing written.
   Target is super_admin, active, and is the only active super_admin ->
   409 last_super_admin. Old or new role in (admin, super_admin) and the
   actor's locked role is not super_admin -> 403 forbidden. UPDATE users
   SET role. INSERT audit_logs user.role_changed {from, to}, actor role
   from the locked row. commit. 200 UserAdminOut.
5. POST /users/{id}/suspend|restore|archive {reason} - self -> 400;
   lock_people; target role admin/super_admin and actor not super_admin
   -> 403; suspend/archive of the only active super_admin -> 409
   last_super_admin; wrong starting status -> 409 invalid_status
   {status}.
   - suspend (active): UPDATE users SET status 'suspended'; UPDATE
     user_sessions SET revoked_at = now() WHERE user_id AND revoked_at IS
     NULL.
   - restore (suspended): UPDATE users SET status = CASE WHEN
     email_verified_at IS NULL THEN 'pending_verification' ELSE 'active'
     END, failed_login_count 0, locked_until NULL.
   - archive (active or suspended): UPDATE users SET status 'archived',
     archived_at now(); revoke sessions as for suspend.
   INSERT audit_logs user.suspended / user.restored / user.archived
   {reason, from_status}; commit; 200 UserAdminOut.
6. POST /users/{id}/unlock - lock_people; admin/super_admin target and
   actor not super_admin -> 403. UPDATE users SET locked_until NULL,
   failed_login_count 0; INSERT audit_logs user.unlocked; commit; 200
   UserAdminOut.
7. GET /audit-logs - from > to -> 400 bad_date_range; cursor ->
   decode or 400 bad_cursor; limit 1..200 (422). SELECT a.*, actor columns
   FROM audit_logs a LEFT JOIN users u ON u.id = a.actor_user_id WHERE
   optional filters (action = :a, or action LIKE :prefix ESCAPE '\' when it
   ends with *; entity_type; entity_id; actor_user_id; occurred_at >= start
   of `from` in Dhaka; occurred_at < start of the day after `to` in Dhaka)
   AND (cursor: occurred_at < :t OR (occurred_at = :t AND id < :id))
   ORDER BY occurred_at DESC, id DESC LIMIT :limit + 1. The extra row
   decides next_cursor. 200.
8. GET /audit-logs/recent - same query, limit 10, no cursor. 200.

## 3. Never zero super_admins with two requests at once

Every change that can remove a super_admin (role change away from
super_admin, suspend, archive) first locks all super_admin rows plus the
target and the actor, in id order, in the same transaction as the UPDATE.
Two super_admins A and B demoting each other: one request (say A's) gets
the locks, sees two active super_admins, demotes B and commits. B's
request was waiting on the same rows; after the wait PostgreSQL re-reads
them: B is no longer super_admin, so the only active super_admin is A, the
target. The check "target is the only active super_admin" runs before the
permission check, so B's request answers 409 last_super_admin and changes
nothing. Because every path locks in id order there is no deadlock.

## 4. Audit cursor

next_cursor = base64url(JSON {"t": last.occurred_at.isoformat(), "id":
str(last.id)}) without padding. Decoding: base64url -> JSON object with
exactly t and id -> datetime.fromisoformat must be timezone-aware -> UUID.
Any failure -> 400 bad_cursor. Paging uses (occurred_at, id) strictly
below the cursor, so rows added later (always newer) never shift pages and
rows with the same occurred_at are split by id without gaps or repeats.

## 5. Commands run later

1. python tools/deploy_api.py - uploads api/ to the live API app (no env
   or pip change); new admin routes go live (admin-only).
2. python tools/test_api.py - pytest on dcenter_staging, rolled back; the
   five row counts before and after via tools/remote_db.py sql staging
   (read-only).
3. python tools/deploy_web.py - adds /set-password to the live website.
4. git commit (no push).

## 6. Coverage

Functional rules
- One audit row per change, same commit, actor + locked role: section 2.
- Never zero active super_admins: section 3.
- Admin vs super_admin hierarchy: routes 3-6 checks on the locked actor
  role.
- Suspended/archived signed out at once: sessions revoked in the same
  commit; current_user also needs status active.
- Audit log read-only: only GET routes; DB trigger blocks changes anyway.

Edge cases
- Mutual demotion: section 3 (409 for the second).
- Invite email differing in case: lower(email) lookup -> email_exists.
- Invite link after 72 h: BE-02 reset answers invalid_token; resend path
  in route 3.
- q with % or _: escaped, ESCAPE '\'.
- Bad cursor: 400 bad_cursor. from after to: 400 bad_date_range.

Non-functional
- Users list: 10k rows, count + ILIKE scan is well under 200 ms; audit
  query uses audit_logs_occurred_at index (and (entity_type, entity_id)
  when filtered).
- ASCII, LF, no BOM.

Tests
- access -> test_admin_users.py::test_access (every route for member and
  finance 403; admin and super_admin GET /users 200).
- list -> test_list_filters.
- invite -> test_invite (finance by admin, admin by admin 403, admin by
  super_admin, duplicate 409, resend, reset activates).
- role -> test_role_changes and test_last_super_admin_under_lock (service
  called with a stale actor whose row was demoted in the same transaction:
  exactly what the second request of a race sees -> 409).
- suspend/restore/archive -> test_status_changes.
- concurrency -> section 3, plus the lock statement is asserted in
  staff_service (single FOR UPDATE statement).
- audit -> test_admin_audit.py (actions, actor, details; user.* prefix;
  three pages no gaps/repeats with equal timestamps; bad cursor; bad date
  range; recent <= 10).
- BE-01 and BE-02 tests still run.

Acceptance
- pytest + unchanged counts: command 2.
- Manual check as super admin: on live after the owner's account is
  promoted (no dev server on this host): list users, invite a staff account
  to an address the owner controls, see the outbox row (read-only SQL
  count) and /v1/admin/audit-logs/recent.

## 7. Open questions
1. Invite resend for a still-pending invite with a different role than the
   first invite answers 409 email_exists (the role must match); change the
   role after the person has set a password.
2. Invite emails stay queued until mail is set up on the admin Settings
   page (BE-03 settings already exist).

## 8. Review (2026-11-26)
All routes, rules, edge cases, tests and acceptance items above: covered.
Checked: no route reachable by member/finance/content_editor (router-level
require_roles("admin")); an admin cannot touch admin/super_admin (target role,
new role and invite role checked against the actor's locked role); the last
active super_admin cannot be removed by role change, suspend or archive
(section 3); every change writes one audit row; no response has
password_hash or a token; SQL is fixed text with bound values only (optional
filters are fixed fragments); tests use rolled-back transactions only.
Outside Scope: items 10 (conftest fixture) and 11 (/set-password page).
Fixed in the plan: invite re-reads the actor's role FOR SHARE.
