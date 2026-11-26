-- run_as: app
-- t02: the starting settings exist with the reference home page blocks.
DO $$
DECLARE v jsonb;
BEGIN
  SELECT value INTO v FROM dcab.site_settings_public_v WHERE key = 'home.member_benefits';
  IF jsonb_array_length(v) <> 6 OR v -> 0 ->> 'title' <> 'Digital QR ID' OR v -> 0 ->> 'icon' <> U&'\+01FAAA'
     OR v -> 5 ->> 'text' <> 'Be found by members' THEN
    RAISE EXCEPTION 't02_settings_seed: member benefits differ: %', v;
  END IF;
  SELECT value INTO v FROM dcab.site_settings_public_v WHERE key = 'home.portals';
  IF jsonb_array_length(v) <> 3 OR v -> 1 ->> 'title' <> 'Admin Portal' OR v -> 2 ->> 'href' <> '/apply'
     OR v -> 1 ->> 'icon' <> U&'\+01F6E1\FE0F' THEN
    RAISE EXCEPTION 't02_settings_seed: portals differ: %', v;
  END IF;
  SELECT value INTO v FROM dcab.site_settings_public_v WHERE key = 'home.member_benefits_badge';
  IF v <> '["Stronger network", "Brighter future"]'::jsonb THEN RAISE EXCEPTION 't02_settings_seed: badge differs'; END IF;
  SELECT value INTO v FROM dcab.site_settings_public_v WHERE key = 'contact';
  IF v ->> 'address' <> 'Dhaka, Bangladesh' THEN RAISE EXCEPTION 't02_settings_seed: contact differs'; END IF;
  IF NOT EXISTS (SELECT 1 FROM dcab.site_settings_public_v WHERE key = 'social') THEN
    RAISE EXCEPTION 't02_settings_seed: social missing';
  END IF;
  RAISE NOTICE 'OK t02_settings_seed';
END
$$;
