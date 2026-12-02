-- DB-24 Staff permissions per person (specs/backend/18_staff_permissions.md), for BE-18.
-- Additive; applied by db/migrate.sh as dcenter_migrator inside one transaction.
-- One row per staff person: areas added to (grants) and removed from (denies) the role's defaults.

CREATE TABLE dcab.staff_permissions (
  id          uuid PRIMARY KEY DEFAULT dcab.gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  grants      text[] NOT NULL DEFAULT '{}',
  denies      text[] NOT NULL DEFAULT '{}',
  updated_by  uuid NULL REFERENCES dcab.users (id) ON DELETE RESTRICT,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT staff_permissions_user_id_key UNIQUE (user_id),
  CONSTRAINT staff_permissions_grants_valid CHECK (grants <@ ARRAY[
    'applications', 'members_view', 'members_edit', 'categories', 'finance', 'finance_reverse', 'content',
    'events', 'committees', 'messages', 'broadcasts', 'assistant', 'reports', 'audit', 'site_settings',
    'users']::text[]),
  CONSTRAINT staff_permissions_denies_valid CHECK (denies <@ ARRAY[
    'applications', 'members_view', 'members_edit', 'categories', 'finance', 'finance_reverse', 'content',
    'events', 'committees', 'messages', 'broadcasts', 'assistant', 'reports', 'audit', 'site_settings',
    'users']::text[]),
  CONSTRAINT staff_permissions_no_overlap CHECK (NOT (grants && denies)),
  CONSTRAINT staff_permissions_no_nulls CHECK (array_position(grants, NULL) IS NULL
                                               AND array_position(denies, NULL) IS NULL)
);
CREATE INDEX staff_permissions_updated_by_idx ON dcab.staff_permissions (updated_by);
CREATE TRIGGER staff_permissions_set_updated_at BEFORE UPDATE ON dcab.staff_permissions
  FOR EACH ROW EXECUTE PROCEDURE dcab.set_updated_at();

-- Guards (CLAUDE.md, specs/db/03c_owner_guards.md): no TRUNCATE, no DELETE for the app
CREATE TRIGGER _guard_truncate BEFORE TRUNCATE ON dcab.staff_permissions
  FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only();
CREATE TRIGGER _guard_owner_only BEFORE DELETE ON dcab.staff_permissions
  FOR EACH STATEMENT EXECUTE PROCEDURE dcab.guard_owner_only();
