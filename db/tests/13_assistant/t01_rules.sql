-- run_as: app
-- t01: DB-13 rules: five starting answers; keyword rules; static answers need text; known sources
--      only; topics unique in any case; question length; reviewed_by needs reviewed_at; no DELETE.
BEGIN;
DO $$
DECLARE ok boolean; n integer; aid uuid; t text;
BEGIN
  SELECT count(*) INTO n FROM dcab.assistant_answers
  WHERE topic IN ('Membership fees', 'Renewal', 'Digital ID', 'Events', 'Applications') AND is_active;
  IF n <> 5 THEN RAISE EXCEPTION 't01_rules: % of 5 starting answers found', n; END IF;
  IF NOT EXISTS (SELECT 1 FROM dcab.assistant_answers WHERE topic = 'Membership fees'
                 AND answer_source = 'membership_fees' AND U&'\09AB\09BF' = ANY(keywords)) THEN
    RAISE EXCEPTION 't01_rules: fees answer has no Bangla keyword';
  END IF;

  INSERT INTO dcab.assistant_answers (topic, keywords, answer) VALUES ('t01 topic', ARRAY['alpha', 'beta'], 'Text')
  RETURNING id INTO aid;
  UPDATE dcab.assistant_answers SET display_order = 5 WHERE id = aid;

  FOREACH t IN ARRAY ARRAY['upper', 'short', 'many', 'empty', 'static', 'source', 'dup'] LOOP
    ok := false;
    BEGIN
      CASE t
        WHEN 'upper'  THEN INSERT INTO dcab.assistant_answers (topic, keywords, answer) VALUES ('t01 a', ARRAY['Fee'], 'x');
        WHEN 'short'  THEN INSERT INTO dcab.assistant_answers (topic, keywords, answer) VALUES ('t01 b', ARRAY['f'], 'x');
        WHEN 'many'   THEN INSERT INTO dcab.assistant_answers (topic, keywords, answer)
                           SELECT 't01 c', array_agg('kw' || g), 'x' FROM generate_series(1, 31) g;
        WHEN 'empty'  THEN INSERT INTO dcab.assistant_answers (topic, keywords, answer) VALUES ('t01 d', '{}', 'x');
        WHEN 'static' THEN INSERT INTO dcab.assistant_answers (topic, keywords) VALUES ('t01 e', ARRAY['gamma']);
        WHEN 'source' THEN INSERT INTO dcab.assistant_answers (topic, keywords, answer_source)
                           VALUES ('t01 f', ARRAY['gamma'], 'ai_model');
        WHEN 'dup'    THEN INSERT INTO dcab.assistant_answers (topic, keywords, answer) VALUES ('T01 TOPIC', ARRAY['gamma'], 'x');
      END CASE;
    EXCEPTION WHEN check_violation OR unique_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't01_rules: % accepted', t; END IF;
  END LOOP;
  INSERT INTO dcab.assistant_answers (topic, keywords, answer_source) VALUES ('t01 live', ARRAY['delta'], 'upcoming_events');

  INSERT INTO dcab.assistant_unanswered (question) VALUES ('hello');
  FOREACH t IN ARRAY ARRAY['', repeat('q', 501)] LOOP
    ok := false;
    BEGIN
      INSERT INTO dcab.assistant_unanswered (question) VALUES (t);
    EXCEPTION WHEN check_violation THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't01_rules: question of % characters accepted', char_length(t); END IF;
  END LOOP;
  ok := false;
  BEGIN
    INSERT INTO dcab.assistant_unanswered (question, reviewed_by)
    SELECT 'x', id FROM dcab.users LIMIT 1;
  EXCEPTION WHEN check_violation THEN ok := true;
  END;
  IF NOT ok THEN RAISE EXCEPTION 't01_rules: reviewed_by without reviewed_at accepted'; END IF;

  FOREACH t IN ARRAY ARRAY['assistant_answers', 'assistant_unanswered'] LOOP
    ok := false;
    BEGIN
      EXECUTE format('DELETE FROM dcab.%I', t);
    EXCEPTION WHEN insufficient_privilege THEN ok := true;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't01_rules: app could DELETE from %', t; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t01_rules'; END $$;
