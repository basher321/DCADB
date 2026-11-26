# DB-03c Owner guard triggers (cPanel group-role grants)

Problem
cPanel gives the group role named like each database (dcenter_dcab,
dcenter_staging) ALL rights on existing tables, and dcenter_app is a member
of that role. 0005 revoked those grants on 2026-11-26 06:57; by 07:10 cPanel
had granted them again on live and staging. With them the app can DELETE and
TRUNCATE users, members and applications and write the migration ledger,
breaking DB-01, DB-02 and DB-03 rules. We cannot change role membership or
create event triggers (no superuser), so revoking cannot be made to last.

Decision (2026-11-26)
Enforce the rules with triggers, which apply whatever is granted. Table
owners can drop or disable triggers; the app is never an owner.

Contract (db/migrations/0007_owner_guard_triggers.sql)
- dcab.guard_owner_only(): raises insufficient_privilege
  '<OP> on <schema>.<table> is reserved for the owner role' unless
  current_user owns the table.
- Every table in dcab: trigger _guard_truncate BEFORE TRUNCATE FOR EACH
  STATEMENT.
- Every table in dcab except user_sessions, auth_tokens and
  application_documents (where the app may DELETE by spec): trigger
  _guard_owner_only BEFORE DELETE FOR EACH STATEMENT; on audit_logs BEFORE
  UPDATE OR DELETE. (0007 created these FOR EACH ROW; a row trigger does not
  fire when no row matches, so 0008 replaced them with statement triggers,
  which fire for every statement.)
- dcab_meta.schema_migrations: _guard_owner_only BEFORE INSERT OR UPDATE OR
  DELETE, and _guard_truncate.
- Names start with "_" so they fire before other triggers (name order) and
  the app always gets insufficient_privilege, as the existing tests expect.
- From now on every new dcab table's migration adds these triggers
  (CLAUDE.md); 00_common/t02 fails otherwise.

Tests
- 00_common/t02_guard_triggers replaces t02_no_group_grants (which can never
  pass while cPanel re-grants): every table has its guards, enabled, calling
  dcab.guard_owner_only() with the right events.
- The existing privilege tests (01_foundation/t06, 02_users_auth_audit/t06,
  03_membership/t09, 03b_membership_ext/t10) now pass with or without the
  cPanel grants.
- 02_users_auth_audit/t08 and 03_membership/t12 (as owner) still pass.

Residual risk
The group grant also gives TRIGGER and REFERENCES. With TRIGGER the app could
add its own trigger to a dcab table using a function it creates in schema
public. That needs code already running as the app, which can read and write
the data anyway. Removing it needs the host to change role membership.

Acceptance
- Staging: 0006, 0007 and 0008 apply; all five test folders pass while the
  cPanel grants are present.
- Live: 0006, 0007 and 0008 apply; ledger has 8 rows.
