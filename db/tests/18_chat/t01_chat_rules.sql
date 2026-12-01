-- run_as: app
-- t01 (DB-23, migration 0028): chat tables keep their rules for the app role: one direct chat per
--     pair, groups need a title, a deleted message keeps no body or file, one reaction per person
--     per message, a person cannot block themselves, and the app can neither DELETE nor TRUNCATE.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  u1 uuid; u2 uuid; c uuid; g uuid; m uuid; k text; failed boolean;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t01chat1@x.com', 'Chat One', h) RETURNING id INTO u1;
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t01chat2@x.com', 'Chat Two', h) RETURNING id INTO u2;
  k := least(u1::text, u2::text) || ':' || greatest(u1::text, u2::text);
  INSERT INTO dcab.chats (kind, direct_key, created_by) VALUES ('direct', k, u1) RETURNING id INTO c;

  failed := false;
  BEGIN
    INSERT INTO dcab.chats (kind, direct_key, created_by) VALUES ('direct', k, u2);
  EXCEPTION WHEN unique_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_rules: a second direct chat for the same pair was accepted'; END IF;

  failed := false;
  BEGIN
    INSERT INTO dcab.chats (kind, direct_key, created_by)
    VALUES ('direct', greatest(u1::text, u2::text) || ':' || least(u1::text, u2::text), u2);
  EXCEPTION WHEN check_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_rules: a direct key in the wrong order was accepted'; END IF;

  failed := false;
  BEGIN
    INSERT INTO dcab.chats (kind, created_by) VALUES ('group', u1);
  EXCEPTION WHEN check_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_rules: a group without a title was accepted'; END IF;
  INSERT INTO dcab.chats (kind, title, created_by) VALUES ('group', 'Test group', u1) RETURNING id INTO g;

  INSERT INTO dcab.chat_participants (chat_id, user_id, role) VALUES (c, u1, 'member'), (c, u2, 'member');
  failed := false;
  BEGIN
    INSERT INTO dcab.chat_participants (chat_id, user_id) VALUES (c, u1);
  EXCEPTION WHEN unique_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_rules: the same person joined a chat twice'; END IF;

  INSERT INTO dcab.chat_messages (chat_id, sender_user_id, kind, body) VALUES (c, u1, 'text', 'Hello') RETURNING id INTO m;
  failed := false;
  BEGIN
    UPDATE dcab.chat_messages SET deleted_at = now() WHERE id = m;
  EXCEPTION WHEN check_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_rules: a deleted message kept its text'; END IF;
  UPDATE dcab.chat_messages SET deleted_at = now(), body = NULL WHERE id = m;

  failed := false;
  BEGIN
    INSERT INTO dcab.chat_messages (chat_id, sender_user_id, kind) VALUES (c, u1, 'text');
  EXCEPTION WHEN check_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_rules: an empty text message was accepted'; END IF;

  INSERT INTO dcab.chat_reactions (message_id, user_id, emoji) VALUES (m, u2, 'x');
  failed := false;
  BEGIN
    INSERT INTO dcab.chat_reactions (message_id, user_id, emoji) VALUES (m, u2, 'y');
  EXCEPTION WHEN unique_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_rules: two reactions by one person on one message'; END IF;

  failed := false;
  BEGIN
    INSERT INTO dcab.chat_blocks (blocker_user_id, blocked_user_id) VALUES (u1, u1);
  EXCEPTION WHEN check_violation THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_rules: a person blocked themselves'; END IF;

  failed := false;
  BEGIN
    DELETE FROM dcab.chat_messages WHERE id = m;
  EXCEPTION WHEN insufficient_privilege OR restrict_violation OR raise_exception THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_rules: the app deleted a chat message'; END IF;

  failed := false;
  BEGIN
    TRUNCATE dcab.chat_presence;
  EXCEPTION WHEN insufficient_privilege OR restrict_violation OR raise_exception OR feature_not_supported THEN failed := true;
  END;
  IF NOT failed THEN RAISE EXCEPTION 't01_chat_rules: the app truncated chat_presence'; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t01_chat_rules'; END $$;
