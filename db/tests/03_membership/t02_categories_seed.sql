-- run_as: app
-- t02: the four starting categories exist with the spec's codes, fees, billing, validity and documents.
DO $$
DECLARE bad text;
BEGIN
  WITH expected (code, name, fee_poisha, billing_period, validity_months, docs, sort_order) AS (VALUES
    ('student', 'Student', 50000::bigint, 'annual', 12, ARRAY['photo','national_id','student_id'], 1),
    ('professional', 'Professional', 200000::bigint, 'annual', 12, ARRAY['photo','national_id','employment_proof'], 2),
    ('life', 'Life member', 2500000::bigint, 'one_time', NULL::int, ARRAY['photo','national_id','employment_proof'], 3),
    ('general', 'General / Associate', 100000::bigint, 'annual', 12, ARRAY['photo','national_id'], 4))
  SELECT string_agg(e.code, ', ') INTO bad
  FROM expected e
  LEFT JOIN dcab.membership_categories c ON c.code = e.code
  WHERE c.id IS NULL OR c.name <> e.name OR c.fee_poisha <> e.fee_poisha
     OR c.billing_period <> e.billing_period OR c.validity_months IS DISTINCT FROM e.validity_months
     OR c.required_document_kinds <> e.docs OR c.sort_order <> e.sort_order
     OR NOT c.is_active OR c.applicant_type <> 'individual';
  IF bad IS NOT NULL THEN RAISE EXCEPTION 't02_categories_seed: missing or wrong: %', bad; END IF;
  RAISE NOTICE 'OK t02_categories_seed';
END
$$;
