# BE-18 Staff permissions per person (DB-24)

Why: the owner asked (2026-12-02) for real staff permissions on the Users and
staff page (/admin/users), set per person and only by a super admin. Until
now every check used the role alone (Content editor, Finance, Admin), so the
dashboard chips "Admin roles" and "Staff permissions" opened the same role
list. Nothing else in the software is added or removed.

Scope: db/migrations/0030_staff_permissions.sql; db/tests/19_staff_permissions/;
api/app/core/permissions.py (new); api/app/core/auth.py (CurrentUser gets
permissions, require_permission); every admin router that used
require_roles for an area below (same routes, the dependency changes);
api/app/api/files.py, member_finance.py, certificates.py (inline checks);
api/app/services/dashboard_service.py + api/app/api/admin_dashboard.py
(sections by permission); api/app/services/staff_service.py (read / set
permissions; a role change resets them); api/app/schemas/admin_users.py,
auth.py (permissions in /v1/auth/me, /session and the login answer);
api/app/api/auth.py, api/app/api/admin_users.py (two routes);
api/tests/test_staff_permissions.py (new), test_dashboard.py and
test_auth_login.py (new build() argument, new user field);
web/src/lib/api.ts, web/src/app/admin/dashboard.tsx,
web/src/app/admin/content/content-form.tsx,
web/src/app/admin/committees/committees-form.tsx,
web/src/app/admin/users/users-form.tsx, web/src/app/globals.css.
No new package.

## Areas (fixed list; defaults equal today's role rules exactly)
| key | label | default for |
|---|---|---|
| applications | Membership applications (review, approve, reject, applicant files) | admin |
| members_view | See members and change requests | admin, finance |
| members_edit | Change members, decide change requests, revoke certificates | admin |
| categories | Membership types | admin |
| finance | Payments, invoices, cash, finance summary, other people's receipts | admin, finance |
| finance_reverse | Reverse (refund) payments | admin |
| content | Website content: pages, news, notices, publications, gallery, partners, banners, media | admin, content_editor |
| events | Events, registrations, check-in, event certificates, training | admin, content_editor |
| committees | Committees and leadership | admin, content_editor |
| messages | Contact messages (read, reply) | admin, content_editor |
| broadcasts | Broadcast emails and the mail queue | admin |
| assistant | AI assistant answers | admin, content_editor |
| reports | Reports: growth, applications, members by division (also revenue and engagement) | admin |
| audit | Audit log (and dashboard activity) | admin |
| site_settings | Site settings at /v1/admin/site-settings | admin |
| users | Users and staff page (invite, roles, suspend, unlock) | admin |

Revenue report: finance or reports. Engagement report: events or reports.
Dashboard: any staff role as today; sections members (every staff role),
money (finance), events (events), activity (audit), inbox (messages).

## Rules
1. Effective permissions = role defaults + added - removed. Super admin
   always has every area and cannot be changed; a member has none and none
   can be added. Only content_editor, finance and admin accounts have a
   permission list.
2. Only a super admin reads another person's list in detail and changes it;
   nobody changes their own. The Users and staff rules that protect admins
   and super admins (only a super admin manages them) stay as they are.
3. A role change resets the person's list to the new role's defaults
   (written in the same audit row as the role change).
4. Each request reads permissions with the session, so a change counts on
   the person's next request; no new sign-in needed.
5. Every change writes audit_logs action user.permissions_changed with the
   added and removed areas, in the same transaction.
6. The super-admin Settings page (/v1/admin/settings, signature, LLM test)
   stays super admin only and is not an area.

## API
- GET /v1/auth/me and /v1/auth/session: user.permissions (effective keys,
  sorted). Other user fields unchanged.
- GET /v1/admin/users/{id}/permissions (super admin) ->
  {user_id, role, editable, items: [{key, label, default, allowed}]}
- PUT /v1/admin/users/{id}/permissions (super admin) {permissions: [keys]}
  (the full wanted list) -> same as GET. 400 cannot_change_self,
  409 not_staff (member or super admin), 422 unknown key.

## DB-24 (migration 0030_staff_permissions.sql)
Table dcab.staff_permissions: id, user_id (unique, FK users), grants text[],
denies text[] (both default '{}', each only keys from the list above, no key
in both), updated_by (FK users, indexed), created_at, updated_at (trigger).
One row per person, written with INSERT ... ON CONFLICT (user_id) DO UPDATE;
the app never deletes (guards _guard_truncate and _guard_owner_only).

Tests: DB t01 (app) unknown key refused, a key in both lists refused, one row
per person, app cannot DELETE or TRUNCATE; 00_common FK index and guards.
API test_staff_permissions.py: defaults equal the old role rules for every
area; adding an area opens exactly its routes (finance + content -> post a
notice); removing one closes them (admin - applications -> 403); super admin
only for GET/PUT, not self, not member or super admin; role change resets;
/v1/auth/me lists permissions; dashboard sections follow permissions; audit
row written. Regression: all DB folders and the full API suite.
