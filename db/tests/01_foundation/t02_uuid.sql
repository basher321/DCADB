-- run_as: app
-- t02: dcab.gen_random_uuid() gives 1000 distinct version-4 (RFC 4122 variant) uuids.
DO $$
DECLARE n int; bad int;
BEGIN
  SELECT count(DISTINCT u), count(*) FILTER (WHERE u::text !~ '^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$')
    INTO n, bad
    FROM (SELECT dcab.gen_random_uuid() AS u FROM generate_series(1, 1000)) s;
  IF n <> 1000 THEN RAISE EXCEPTION 't02_uuid: only % distinct of 1000', n; END IF;
  IF bad <> 0 THEN RAISE EXCEPTION 't02_uuid: % values are not version-4 uuids', bad; END IF;
  RAISE NOTICE 'OK t02_uuid';
END
$$;
