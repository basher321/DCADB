-- run_as: app
-- t02: the four categories have the benefits, voting, committee and eligibility values of DB-03b.
DO $$
DECLARE bad text;
BEGIN
  WITH expected (code, benefits, voting, committee) AS (VALUES
    ('student', '["Directory listing", "Digital ID", "Event discounts"]'::jsonb, false, false),
    ('general', '["Member portal access", "Digital ID after approval", "Event registration", "Listed in directory after admin approval"]'::jsonb, false, false),
    ('professional', '["Everything in Student", "Certificates", "Committee eligibility", "Career network"]'::jsonb, false, true),
    ('life', '["One-time payment", "Voting rights", "Priority support", "Lifetime ID"]'::jsonb, true, true))
  SELECT string_agg(e.code, ', ') INTO bad
  FROM expected e
  LEFT JOIN dcab.membership_categories c ON c.code = e.code
  WHERE c.id IS NULL OR c.benefits <> e.benefits OR c.has_voting_rights <> e.voting
     OR c.committee_eligible <> e.committee OR c.eligibility_note IS DISTINCT FROM c.description;
  IF bad IS NOT NULL THEN RAISE EXCEPTION 't02_category_values: missing or wrong: %', bad; END IF;
  RAISE NOTICE 'OK t02_category_values';
END
$$;
