-- run_as: app
-- t04: dcenter_app cannot UPDATE (or DELETE) page_revisions.
BEGIN;
DO $$
DECLARE pg uuid; s text; ok boolean;
BEGIN
  INSERT INTO dcab.pages (slug, title, body_markdown) VALUES ('t04-page', 'Fixed Page', 'old') RETURNING id INTO pg;
  UPDATE dcab.pages SET body_markdown = 'new' WHERE id = pg;

  FOREACH s IN ARRAY ARRAY[
    format('UPDATE dcab.page_revisions SET body_markdown = ''forged'' WHERE page_id = %L', pg),
    format('DELETE FROM dcab.page_revisions WHERE page_id = %L', pg)] LOOP
    ok := false;
    BEGIN
      EXECUTE s;
    EXCEPTION WHEN insufficient_privilege THEN ok := true;
              WHEN OTHERS THEN
                IF SQLERRM = 'page_revisions is append-only' THEN ok := true; ELSE RAISE; END IF;
    END;
    IF NOT ok THEN RAISE EXCEPTION 't04_revisions_fixed: allowed: %', s; END IF;
  END LOOP;
END
$$;
ROLLBACK;
DO $$ BEGIN RAISE NOTICE 'OK t04_revisions_fixed'; END $$;
