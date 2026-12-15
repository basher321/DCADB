-- run_as: app
-- t04: committee_public_v gives positions in the website serial order with the right labels;
--      position_order sorts people within one position.
BEGIN;
DO $$
DECLARE com uuid; got text; want text;
BEGIN
  INSERT INTO dcab.committees (slug, name, kind) VALUES ('t04-sub', 'Order Committee', 'sub') RETURNING id INTO com;
  -- inserted in reverse order on purpose
  INSERT INTO dcab.committee_members (committee_id, full_name, position, position_order) VALUES
    (com, 'Member Two', 'member', 2), (com, 'Member One', 'member', 1),
    (com, 'Convener P', 'convener', 0), (com, 'Lifetime L', 'lifetime_general_member', 0),
    (com, 'Founding F', 'founding_member', 0), (com, 'Digital M', 'digital_marketing', 0),
    (com, 'Exec E', 'executive_member', 0), (com, 'Treasurer T', 'treasurer', 0),
    (com, 'Joint J', 'joint_secretary', 0), (com, 'General G', 'general_secretary', 0),
    (com, 'Adviser A', 'adviser', 0), (com, 'Head H', 'head_regulatory_compliance', 0),
    (com, 'Director D', 'director', 0),
    (com, 'VPGS Q', 'vice_president_general_secretary', 0),
    (com, 'Vice V', 'vice_president', 0), (com, 'Senior S', 'sr_vice_president', 0),
    (com, 'Founder Z', 'founder_president', 0);

  SELECT string_agg(position_rank || ':' || position_label || ':' || full_name, '|'
                    ORDER BY position_rank, position_order, full_name) INTO got
  FROM dcab.committee_public_v WHERE committee_slug = 't04-sub';
  want := '1:Founder & President:Founder Z|2:Sr. Vice President:Senior S|3:Vice President:Vice V|'
       || '4:Vice President & General Secretary:VPGS Q|'
       || '5:Director:Director D|6:Head of Regulatory and Compliance:Head H|7:Advisor:Adviser A|'
       || '8:General Secretary:General G|9:Joint Secretary:Joint J|10:Treasurer:Treasurer T|'
       || '11:Executive Member:Exec E|12:Founding Members:Founding F|13:Digital Marketing:Digital M|'
       || '14:Lifetime General Member:Lifetime L|15:Convener:Convener P|'
       || '16:Member:Member One|16:Member:Member Two';
  IF got IS DISTINCT FROM want THEN RAISE EXCEPTION 't04_view_order: got %', got; END IF;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t04_view_order'; END $$;
