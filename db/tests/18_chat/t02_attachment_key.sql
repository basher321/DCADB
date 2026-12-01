-- run_as: app
-- t02 (DB-23, migrations 0028 + 0029): a chat file row with a normal storage key is accepted; a key
--     outside private/chat/ or with ".." is refused.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  u uuid; failed boolean; bad text;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('t02chat@x.com', 'Chat Files', h) RETURNING id INTO u;
  INSERT INTO dcab.chat_attachments (uploaded_by, storage_key, kind, content_type, file_name, size_bytes, sha256)
  VALUES (u, 'private/chat/2026/6f1c2a8e-0d6b-4c55-9a43-1b2c3d4e5f60.jpg', 'image', 'image/jpeg', 'a.jpg', 10,
          repeat('a', 64));
  FOREACH bad IN ARRAY ARRAY['private/media/x.jpg', 'private/chat/../x.jpg', 'private/chat/X.jpg'] LOOP
    failed := false;
    BEGIN
      INSERT INTO dcab.chat_attachments (uploaded_by, storage_key, kind, content_type, file_name, size_bytes, sha256)
      VALUES (u, bad, 'image', 'image/jpeg', 'a.jpg', 10, repeat('a', 64));
    EXCEPTION WHEN check_violation THEN failed := true;
    END;
    IF NOT failed THEN RAISE EXCEPTION 't02_attachment_key: key % was accepted', bad; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t02_attachment_key'; END $$;
