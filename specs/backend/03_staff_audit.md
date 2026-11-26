# BE-03 Staff management and audit log

Purpose
Let admins see and manage accounts (invite staff, change roles, suspend,
restore, archive) within safe limits, and read the audit log, so the admin
"User and staff management" module and the audit log card can be built on
these routes.

Scope
Exactly these files and changes, nothing else:
- backend/app/services/staff_service.py  rules below, plain SQL.
- backend/app/api/admin_users.py         user and staff routes.
- backend/app/api/admin_audit.py         audit log routes.
- backend/app/schemas/admin_users.py, backend/app/schemas/audit.py
- backend/app/core/pagination.py         page/limit and cursor helpers.
- backend/tests/test_admin_users.py, test_admin_audit.py
- main.py: include the two routers.
No new packages. No database change. No membership, finance or frontend
work. BE-01 and BE-02 files change only for wiring.

Contract
All routes are under /api/v1/admin and need require_roles("admin")
(super_admin always passes). Request bodies forbid extra fields.

Users
1. GET /users?q=&role=&status=&page=1&limit=25
   - q matches email or full_name, case-insensitive, contains; at most 100
     characters.
   - role and status must be values from the users CHECK lists.
   - limit 1..100 (default 25). Sorted by created_at DESC, id DESC.
   - 200 {"items": [UserAdminOut], "page", "limit", "total"}.
2. GET /users/{id} - 200 UserAdminOut plus last 20 audit rows about this
   user; 404 not_found.
   UserAdminOut = {id, email, full_name, phone, role, status,
   email_verified_at, last_login_at, locked_until, created_at, archived_at}.
   Never password_hash.
3. POST /staff/invite {email, full_name, role}
   - role is one of content_editor, finance, admin; only a super_admin may
     invite an admin.
   - New email: creates the user with that role, status
     pending_verification, a random unusable password hash (argon2id of
     random bytes), an auth_tokens row (reset_password, expires in 72
     hours), and queues email template auth.staff_invite (is_mandatory) with
     link_enc of PUBLIC_BASE_URL/set-password?token=<token>. When the person
     sets a password through BE-02's /password/reset, the backend also sets
     email_verified_at and status active if they were pending_verification.
     (This is a small change to the reset rule in auth_service; it is in
     scope.)
   - Existing email: 409 code email_exists (admins may see this; it is not
     a public route).
   - Audit staff.invited with details {role}. 201 UserAdminOut.
4. PATCH /users/{id}/role {role}
   - Allowed values: member, content_editor, finance, admin, super_admin.
   - Nobody changes their own role: 400 code cannot_change_self.
   - Only a super_admin may set or remove admin or super_admin: 403
     forbidden otherwise.
   - Removing the last active super_admin: 409 code last_super_admin. The
     check locks the super_admin rows (SELECT ... FOR UPDATE) so two admins
     acting at once cannot both succeed.
   - Same role as now: 200, no change, no audit.
   - Audit user.role_changed with details {from, to}. 200 UserAdminOut.
5. POST /users/{id}/suspend {reason}   reason 5..300 characters
   POST /users/{id}/restore {reason}
   POST /users/{id}/archive {reason}
   - Not on yourself: 400 cannot_change_self.
   - An admin cannot act on an admin or super_admin; only a super_admin can.
   - Suspending or archiving the last active super_admin: 409
     last_super_admin.
   - suspend: status active -> suspended; all the user's sessions revoked.
   - restore: suspended -> active (or pending_verification if the email was
     never verified); failed_login_count 0, locked_until NULL.
   - archive: active or suspended -> archived with archived_at; all sessions
     revoked. Archived accounts cannot be restored by these routes.
   - Wrong starting status: 409 code invalid_status with the current
     status.
   - Audit user.suspended / user.restored / user.archived with details
     {reason, from_status}. 200 UserAdminOut.
6. POST /users/{id}/unlock - clears locked_until and failed_login_count.
   Audit user.unlocked. 200.

Audit log
7. GET /audit-logs?action=&entity_type=&entity_id=&actor_user_id=&from=
   &to=&cursor=&limit=50
   - action may end with * to match a prefix (for example member.*).
   - from and to are dates in Asia/Dhaka; to is inclusive.
   - limit 1..200. Newest first by (occurred_at, id); cursor is an opaque
     base64 of the last (occurred_at, id) so pages stay correct while new
     rows arrive.
   - Each item: {id, occurred_at, action, entity_type, entity_id, summary,
     details, actor: {id, full_name, email, role} or null, ip}.
   - 200 {"items": [...], "next_cursor": "..." or null}.
8. GET /audit-logs/recent - the newest 10 items, for the admin home card.

Functional rules
- Every change in this step writes exactly one audit row in the same
  transaction, with the acting admin as actor and their role.
- The system never ends up with zero active super_admins.
- An admin can manage members and non-admin staff; only a super_admin can
  manage admins and super_admins.
- A suspended or archived person is signed out at once.
- The audit log is read-only through the API; there is no route to change
  or delete it.

Edge cases
- Two super_admins demote each other at the same moment: one succeeds, the
  other gets last_super_admin (guaranteed by the row lock).
- Invite for an email that differs only in letter case from an existing
  one: email_exists.
- Invite link used after 72 hours: invalid_token; the admin can invite
  again only by resending (a new token through /staff/invite for a still
  pending user is allowed and replaces nothing; old tokens just expire).
- q with % or _ characters: treated as plain text, not wildcards.
- Bad cursor: 400 code bad_cursor.
- from after to: 400 code bad_date_range.

Non-functional rules
- User list and audit log pages answer in under 200 ms with the staging
  sample data (10,000 users, 1,000,000 audit rows is the design size; the
  audit query uses the occurred_at and (entity_type, entity_id) indexes).
- Plain UTF-8, LF line endings, no byte-order mark.

Tests (each inside a rolled-back transaction; users made by the test with
@test.invalid emails)
- access: member and finance get 403 on every route; admin and super_admin
  get 200 on GET /users.
- list: q, role and status filters work; q '%' finds nothing special;
  limit 101 gives 422; response never contains password_hash.
- invite: admin invites finance (201, outbox row auth.staff_invite with
  link_enc, token hashed); admin inviting admin gets 403; super_admin can;
  duplicate email 409; setting the password through /password/reset
  activates the account.
- role: self-change 400; admin promoting to admin 403; super_admin
  demoting the only super_admin (another account) leaves one, demoting the
  last gives 409; same role gives 200 with no audit row.
- suspend/restore/archive: suspend revokes sessions and /me then gives 401;
  restore resets the lock; archive then restore gives 409 invalid_status;
  admin suspending a super_admin gets 403; reason 'no' gives 422.
- concurrency: not tested with live parallel requests, because that would
  need committed test rows that cannot be removed. The review step checks
  that the last-super_admin check locks the super_admin rows with
  SELECT ... FOR UPDATE inside the same transaction as the change.
- audit: each change writes one row with the right action, actor and
  details; prefix filter user.* works; cursor pagination returns no
  duplicates and no gaps across three pages; bad cursor 400; recent returns
  at most 10.
All BE-01 and BE-02 tests must still pass.

Acceptance criteria
- pytest passes everything and row counts of users, user_sessions,
  auth_tokens, audit_logs and outbound_messages are unchanged after the run.
- On the dev server, signed in as your super admin: list users, invite a
  test staff account to an address you control, see the queued outbox row,
  and see the audit rows in /audit-logs/recent.

Assumptions
- BE-02 is complete and a super_admin exists.
- Finer permissions than the four staff roles are not needed now.
- Invite emails are only queued until the email sending step.
