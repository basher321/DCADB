# BE-22 Settings > Backup: back up now

Purpose
An admin or super admin can make a backup of the live site at any time from
Settings and is told where it was saved, so the site can be brought back if
it goes down.

Scope
- POST /v1/admin/backup (admin and super admin; require_roles("admin")).
  Runs ~/dcab_backup/dcab_backup.py (deploy/backup, BE-11) with --no-rotate:
  pg_dump -Fc of dcenter_dcab checked with pg_restore --list, and
  ~/dcab_files/live copied to ~/dcab_backups/prod/files/YYYYMMDD. Nothing is
  deleted (old copies are rotated only by the nightly run).
- Answer 200 {"database_file", "database_bytes", "files_folder",
  "files_copied"} (full server paths). Errors: 409 backup_live_only (not
  DCAB_ENV=production), 409 backup_running (one at a time, file lock),
  503 backup_not_installed, 500 backup_failed (with the script's FAILED
  reason; the script never prints secrets).
- The API never reads ~/.dcab_db.json itself; the script does, as before.
- Audit row backup.created (entity_type backup) in the same request.
- Settings: tab "Backup" (super admin; admin even without site_settings)
  with "Back up now"; after the run it shows both locations and sizes and a
  reminder that copies hold members' personal data.
- Restore stays as in deploy/README.md part G (deploy/restore_test.py).

Tests: test_backup.py - admin and super admin get the locations and an
audit row; member, content editor, finance 403; signed out 401; not live
409; script failure and unreadable output 500. The script run is replaced
in tests (it would dump the live database). Regression: whole API suite on
staging.
