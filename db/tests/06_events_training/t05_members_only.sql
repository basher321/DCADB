-- run_as: app
-- t05: members_only event: guest fails, suspended member fails, active member succeeds.
--      Public event: guest succeeds.
BEGIN;
DO $$
DECLARE
  h text := '$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g';
  gen uuid; ua uuid; us uuid; ma uuid; ms uuid; mo uuid; pub uuid; ok boolean;
BEGIN
  SELECT id INTO gen FROM dcab.membership_categories WHERE code = 'general';
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('e05a@x.com', 'Active Member', h) RETURNING id INTO ua;
  INSERT INTO dcab.users (email, full_name, password_hash) VALUES ('e05s@x.com', 'Suspended Member', h) RETURNING id INTO us;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name) VALUES ('DCAB-2099-0001', ua, gen, 'Active Member') RETURNING id INTO ma;
  INSERT INTO dcab.members (member_no, user_id, category_id, display_name, status)
  VALUES ('DCAB-2099-0002', us, gen, 'Suspended Member', 'suspended') RETURNING id INTO ms;
  INSERT INTO dcab.events (slug, title, kind, mode, venue_name, starts_at, ends_at, status, published_at)
  VALUES ('t05-agm', 'Annual General Meeting', 'agm', 'in_person', 'Hall',
          now() + interval '2 days', now() + interval '3 days', 'published', now()) RETURNING id INTO mo;
  INSERT INTO dcab.events (slug, title, kind, audience, mode, venue_name, starts_at, ends_at, fee_public_poisha, status, published_at)
  VALUES ('t05-public', 'Public Seminar', 'seminar', 'public', 'in_person', 'Hall',
          now() + interval '2 days', now() + interval '3 days', 30000, 'published', now()) RETURNING id INTO pub;

  ok := false;
  BEGIN
    INSERT INTO dcab.event_registrations (event_id, guest_name, guest_email, ticket_code, status, fee_poisha)
    VALUES (mo, 'Guest Person', 'guest@x.com', 'CCCCCCCCC2', 'pending_payment', 0);
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'members only event' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't05_members_only: guest registered for members-only event'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.event_registrations (event_id, user_id, member_id, ticket_code, status, fee_poisha, confirmed_at)
    VALUES (mo, us, ms, 'CCCCCCCCC3', 'confirmed', 0, now());
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'members only event' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't05_members_only: suspended member registered'; END IF;

  ok := false;
  BEGIN
    INSERT INTO dcab.event_registrations (event_id, user_id, member_id, ticket_code, status, fee_poisha, confirmed_at)
    VALUES (mo, us, ma, 'CCCCCCCCC4', 'confirmed', 0, now());
  EXCEPTION WHEN OTHERS THEN
    IF SQLERRM = 'members only event' THEN ok := true; ELSE RAISE; END IF;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't05_members_only: registered with another person''s membership'; END IF;

  INSERT INTO dcab.event_registrations (event_id, user_id, member_id, ticket_code, status, fee_poisha, confirmed_at)
  VALUES (mo, ua, ma, 'CCCCCCCCC5', 'confirmed', 0, now());
  INSERT INTO dcab.event_registrations (event_id, guest_name, guest_email, ticket_code, status, fee_poisha)
  VALUES (pub, 'Guest Person', 'guest@x.com', 'CCCCCCCCC6', 'pending_payment', 30000);
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t05_members_only'; END $$;
