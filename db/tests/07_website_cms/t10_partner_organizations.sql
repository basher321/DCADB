-- run_as: app
-- t10: partner organizations cab and bitpfc are published with the reference text; bitpfc has
--      three facts; the icons are the cloud and handshake emoji.
DO $$
DECLARE r record; n int;
BEGIN
  SELECT count(*) INTO n FROM dcab.partner_organization_public_v WHERE slug IN ('cab', 'bitpfc');
  IF n <> 2 THEN RAISE EXCEPTION 't10_partner_organizations: % of 2 published', n; END IF;

  SELECT * INTO r FROM dcab.partner_organization_public_v WHERE slug = 'cab';
  IF r.name <> 'Cloud Association of Bangladesh' OR r.accent <> 'navy' OR r.icon <> U&'\2601\FE0F'
     OR jsonb_array_length(r.facts) <> 0
     OR r.short_text <> 'Congratulations and Welcome to Cloud Association of Bangladesh!' || chr(10) || chr(10)
        || 'The Cloud Association is a Bangladesh, nonprofit member organization that shall promote the '
        || 'development of cloud computing technology and related matters.' THEN
    RAISE EXCEPTION 't10_partner_organizations: cab row differs from the reference';
  END IF;

  SELECT * INTO r FROM dcab.partner_organization_public_v WHERE slug = 'bitpfc';
  IF r.name <> 'Bangladesh ICT Professional Friends Club' OR r.accent <> 'teal' OR r.icon <> U&'\+01F91D'
     OR jsonb_array_length(r.facts) <> 3
     OR r.facts -> 0 ->> 'label' <> 'Founder & President' OR r.facts -> 0 ->> 'value' <> 'Md. Feroz Alam'
     OR r.short_text NOT LIKE 'Congratulations and Welcome to Bangladesh ICT Professional Friends Club!%'
     OR strpos(r.short_text, 'A professional community that brings IT and ICT professionals') > 0 THEN
    RAISE EXCEPTION 't10_partner_organizations: bitpfc row differs from the reference';
  END IF;
  RAISE NOTICE 'OK t10_partner_organizations';
END
$$;
