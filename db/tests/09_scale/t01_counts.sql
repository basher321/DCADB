-- run_as: app
-- t01: the sample data is loaded: 10,000 sample members in the four categories (life 1,200,
--      professional 4,300, general 3,500, student 1,000), and member_directory_v has between
--      9,000 and 9,700 rows.
DO $$
DECLARE got text; n bigint;
BEGIN
  SELECT string_agg(c.code || '=' || x.cnt, ',' ORDER BY c.code) INTO got
  FROM (SELECT m.category_id, count(*) AS cnt FROM dcab.members m JOIN dcab.users u ON u.id = m.user_id
        WHERE u.email ~ '^sample\.[0-9]+@example\.test$' GROUP BY m.category_id) x
  JOIN dcab.membership_categories c ON c.id = x.category_id;
  IF got IS DISTINCT FROM 'general=3500,life=1200,professional=4300,student=1000' THEN
    RAISE EXCEPTION 't01_counts: sample members by category: %', got;
  END IF;
  SELECT count(*) INTO n FROM dcab.member_directory_v;
  IF n NOT BETWEEN 9000 AND 9700 THEN RAISE EXCEPTION 't01_counts: member_directory_v has % rows', n; END IF;
  RAISE NOTICE 'OK t01_counts (directory %)', n;
END
$$;
