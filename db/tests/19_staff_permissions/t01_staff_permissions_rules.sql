-- run_as: app
-- t01 (DB-24, migration 0030): staff_permissions keeps its rules for the app role: only known area keys,
--     no key both added and removed, one row per person, upsert works, and the app can neither DELETE
--     nor TRUNCATE.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  u1 uuid; s uuid; failed boolean; g text[];
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash, role) VALUES ('t01perm1@x.com', 'Perm One', h, 'finance')
    RETURNING id INTO u1;
  INSERT INTO dcab.users (email, full_name, password_hash, role) VALUES ('t01perm2@x.com', 'Perm Super', h, 'super_admin')
    RETURNING id INTO s;

  failed := false;
  BEGIN
    INSERT INTO dcab.staff_permissions (user_id, grants) VALUES (u1, ARRAY['everything']);
  EXCEPTION WHEN check_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_staff_permissions_rules: an unknown grant key was accepted'; END IF;

  failed := false;
  BEGIN
    INSERT INTO dcab.staff_permissions (user_id, denies) VALUES (u1, ARRAY['finance', 'root']);
  EXCEPTION WHEN check_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_staff_permissions_rules: an unknown deny key was accepted'; END IF;

  failed := false;
  BEGIN
    INSERT INTO dcab.staff_permissions (user_id, grants, denies) VALUES (u1, ARRAY['content'], ARRAY['content']);
  EXCEPTION WHEN check_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_staff_permissions_rules: a key both added and removed was accepted'; END IF;

  failed := false;
  BEGIN
    INSERT INTO dcab.staff_permissions (user_id, grants) VALUES (u1, ARRAY['content', NULL]);
  EXCEPTION WHEN check_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_staff_permissions_rules: a NULL key was accepted'; END IF;

  INSERT INTO dcab.staff_permissions (user_id, grants, denies, updated_by)
    VALUES (u1, ARRAY['content'], ARRAY['members_view'], s);

  failed := false;
  BEGIN
    INSERT INTO dcab.staff_permissions (user_id) VALUES (u1);
  EXCEPTION WHEN unique_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_staff_permissions_rules: a second row for one person was accepted'; END IF;

  INSERT INTO dcab.staff_permissions (user_id, grants, denies, updated_by) VALUES (u1, ARRAY['events'], '{}', s)
    ON CONFLICT (user_id) DO UPDATE SET grants = EXCLUDED.grants, denies = EXCLUDED.denies,
                                        updated_by = EXCLUDED.updated_by;
  SELECT grants INTO g FROM dcab.staff_permissions WHERE user_id = u1;
  IF g IS DISTINCT FROM ARRAY['events']::text[] THEN
    RAISE EXCEPTION 't01_staff_permissions_rules: upsert did not replace the row (%)', g;
  END IF;

  failed := false;
  BEGIN
    DELETE FROM dcab.staff_permissions WHERE user_id = u1;
  EXCEPTION WHEN insufficient_privilege OR restrict_violation OR raise_exception THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_staff_permissions_rules: the app deleted a row'; END IF;

  failed := false;
  BEGIN
    TRUNCATE dcab.staff_permissions;
  EXCEPTION WHEN insufficient_privilege OR restrict_violation OR raise_exception OR feature_not_supported THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_staff_permissions_rules: the app truncated the table'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t01_staff_permissions_rules'; END $$;
