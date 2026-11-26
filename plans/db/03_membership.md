# Plan: DB-03 Membership (from specs/db/03_membership.md)

1. Write db/migrations/0003_membership.sql in this order:
   a. membership_categories (+ trigger), then the four starting rows.
   b. membership_applications (+ partial unique open index, queue index,
      FK indexes, trigger).
   c. application_documents (+ FK indexes, trigger, guard-delete function and
      trigger).
   d. members (+ unique keys, status / valid_until / directory indexes,
      keep-member_no function and trigger).
   e. member_id_cards (+ active-card partial unique index, plain member_id
      index, keep-verify_code function and trigger).
   f. member_number_counters (+ trigger) and dcab.next_member_no(integer).
   g. Grants: DELETE on application_documents, EXECUTE on next_member_no;
      REVOKE ALL ON the new functions FROM PUBLIC.
2. Write db/tests/03_membership/t01..t12.sql as listed in the spec; shared
   argon2id test hash as in DB-02 tests; every write inside BEGIN/ROLLBACK.
3. Check: ASCII only, LF, no BEGIN/COMMIT in the migration.
4. bash db/migrate.sh --dry-run, then bash db/migrate.sh (staging).
5. run_tests.sh for 00_common, 01_foundation, 02_users_auth_audit,
   03_membership. Fix and re-run until all pass (0003 is not yet on live, so
   while only staging has it a fix means restoring staging from the backup,
   never editing an applied file on live).
6. Commit the spec, plan, migration and tests.
7. bash db/migrate.sh --live; confirm ledger rows and the four categories with
   a read-only query.

Review notes
- Every FK column leads a non-partial index (unique constraints count), so
  00_common/t01 holds: application_id on members is UNIQUE; member_id on
  member_id_cards has a plain index beside the partial unique one.
- next_member_no uses INSERT ... ON CONFLICT (year) DO UPDATE ... RETURNING,
  available in PostgreSQL 10, and needs no extension.
- lpad would truncate numbers above 9999, so the width is
  greatest(4, length(n::text)).
