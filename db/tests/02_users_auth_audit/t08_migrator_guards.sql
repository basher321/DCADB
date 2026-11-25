-- run_as: migrator
-- t08: even dcenter_migrator cannot UPDATE, DELETE or TRUNCATE audit_logs; an audit actor cannot be
--      deleted (foreign_key_violation); deleting a user removes that user's sessions.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  actor uuid; other uuid; aid uuid; ok boolean; n int; s text;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash, role) VALUES ('t08a@x.com', 'Audit Actor', h, 'admin')
  RETURNING id INTO actor;
  INSERT INTO dcab.audit_logs (actor_user_id, actor_role, action, summary)
  VALUES (actor, 'admin', 'member.approved', 't08 row') RETURNING id INTO aid;

  FOREACH s IN ARRAY ARRAY[
      format('UPDATE dcab.audit_logs SET summary = %L WHERE id = %L', 'changed', aid),
      format('DELETE FROM dcab.audit_logs WHERE id = %L', aid),
      'TRUNCATE dcab.audit_logs'] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN OTHERS THEN
      IF SQLERRM = 'audit_logs is append-only' THEN ok := true; ELSE RAISE; END IF;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't08_migrator_guards: allowed on audit_logs: %', s; END IF;
  END LOOP;

  ok := false;
  BEGIN
    DELETE FROM dcab.users WHERE id = actor;
  EXCEPTION WHEN foreign_key_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't08_migrator_guards: deleted a user who is an audit actor'; END IF;

  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t08b@x.com', 'Session Owner', h)
  RETURNING id INTO other;
  INSERT INTO dcab.user_sessions (user_id, token_hash, expires_at)
  VALUES (other, repeat('d', 64), now() + interval '1 day'), (other, repeat('e', 64), now() + interval '1 day');
  INSERT INTO dcab.auth_tokens (user_id, purpose, token_hash, expires_at)
  VALUES (other, 'verify_email', repeat('f', 64), now() + interval '1 hour');
  DELETE FROM dcab.users WHERE id = other;
  SELECT (SELECT count(*) FROM dcab.user_sessions WHERE user_id = other)
       + (SELECT count(*) FROM dcab.auth_tokens WHERE user_id = other) INTO n;
  IF n <> 0 THEN RAISE EXCEPTION 't08_migrator_guards: % sessions/tokens left after deleting user', n; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t08_migrator_guards'; END $$;
