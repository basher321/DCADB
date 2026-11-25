-- run_as: app
-- t03: CHECK constraints reject bad role, status, phone, email, password hash, name, archive state.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  cases text[][] := ARRAY[
    -- label, email, phone, full_name, password_hash, role, status, archived_at
    ARRAY['role owner',              'a1@x.com',    NULL,             'Valid Name', h,       'owner',  'active',   NULL],
    ARRAY['status deleted',          'a2@x.com',    NULL,             'Valid Name', h,       'member', 'deleted',  NULL],
    ARRAY['phone without +880',      'a3@x.com',    '01712345678',    'Valid Name', h,       'member', 'active',   NULL],
    ARRAY['phone operator digit 2',  'a4@x.com',    '+8801212345678', 'Valid Name', h,       'member', 'active',   NULL],
    ARRAY['email no-at-sign',        'no-at-sign',  NULL,             'Valid Name', h,       'member', 'active',   NULL],
    ARRAY['email with space',        'a b@x.com',   NULL,             'Valid Name', h,       'member', 'active',   NULL],
    ARRAY['email no dot after @',    'a7@xcom',     NULL,             'Valid Name', h,       'member', 'active',   NULL],
    ARRAY['password_hash plain',     'a8@x.com',    NULL,             'Valid Name', 'plain', 'member', 'active',   NULL],
    ARRAY['password_hash bcrypt',    'a9@x.com',    NULL,             'Valid Name', '$2b$12$abcdefghijklmnopqrstuv', 'member', 'active', NULL],
    ARRAY['full_name A',             'a10@x.com',   NULL,             'A',          h,       'member', 'active',   NULL],
    ARRAY['archived without date',   'a11@x.com',   NULL,             'Valid Name', h,       'member', 'archived', NULL],
    ARRAY['archived_at while active','a12@x.com',   NULL,             'Valid Name', h,       'member', 'active',   '2026-01-01']
  ];
  i int; ok boolean;
BEGIN
  FOR i IN 1 .. array_length(cases, 1) LOOP
    ok := false;
    BEGIN
      INSERT INTO dcab.users (email, phone, full_name, password_hash, role, status, archived_at)
      VALUES (cases[i][2], cases[i][3], cases[i][4], cases[i][5], cases[i][6], cases[i][7], cases[i][8]::timestamptz);
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't03_checks: % was accepted', cases[i][1]; END IF;
  END LOOP;

  -- A correct row is still accepted (the CHECKs are not over-strict).
  INSERT INTO dcab.users (email, phone, full_name, password_hash, role, status, archived_at)
  VALUES ('good@x.com', '+8801912345678', 'Good Person', h, 'super_admin', 'archived', now());
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t03_checks'; END $$;
