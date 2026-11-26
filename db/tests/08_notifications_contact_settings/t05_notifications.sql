-- run_as: app
-- t05: notification CHECKs reject a bad kind, an empty title and a javascript: link; the unread
--      count for a user counts only unread rows.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  uid uuid; ok boolean; s text; n int;
BEGIN
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('n05@x.com', 'Notified Person', h) RETURNING id INTO uid;
  FOREACH s IN ARRAY ARRAY[
    format('INSERT INTO dcab.notifications (user_id, kind, title) VALUES (%L, ''tweet'', ''Hello'')', uid),
    format('INSERT INTO dcab.notifications (user_id, kind, title) VALUES (%L, ''system'', '''')', uid),
    format('INSERT INTO dcab.notifications (user_id, kind, title, link_url) VALUES (%L, ''system'', ''Hi'', ''javascript:x'')', uid)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't05_notifications: accepted: %', s; END IF;
  END LOOP;

  INSERT INTO dcab.notifications (user_id, kind, title, link_url) VALUES
    (uid, 'payment', 'Payment received', '/member/payments'),
    (uid, 'event', 'Event tomorrow', NULL),
    (uid, 'notice', 'New notice', 'https://dcaban.org/news');
  UPDATE dcab.notifications SET read_at = now() WHERE user_id = uid AND kind = 'event';
  SELECT count(*) INTO n FROM dcab.notifications WHERE user_id = uid AND read_at IS NULL;
  IF n <> 2 THEN RAISE EXCEPTION 't05_notifications: unread count % instead of 2', n; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t05_notifications'; END $$;
