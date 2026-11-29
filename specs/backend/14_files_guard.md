# BE-14 Upload-folder guard

Why: on 2026-11-28 ~/dcab_files (the API's STORAGE_ROOT for live and staging)
was moved by hand into ~/dcab_backup. The API refuses to start without it, so
api.dcaban.org answered 500 and the website showed "NetworkError" until the
folder was moved back (2026-11-29). The owner asked that it never happen again.

Scope: deploy/guard/dcab_files_guard.py (new), tools/setup_cron.py (uploads
the guard and schedules it). No API, website or database change. The API's
start-up check stays as it is.

Contract
- The guard runs from cron every 5 minutes as
  ~/dcab_backup/dcab_files_guard.py with the API's virtualenv Python
  (standard library only).
- Both folders present: exit 0, no output, nothing written.
- ~/dcab_files/live or /staging missing: find a moved or renamed copy (any
  folder under the home folder, up to 3 levels deep, holding live/ or staging/
  with private/ and public/) and rename it back. Exactly one copy is moved;
  with several copies it chooses none and reports them.
- No copy anywhere: live is copied back from the newest
  ~/dcab_backups/prod/files/YYYYMMDD; staging gets empty private/ and public/.
- After a repair the app using the folder is restarted
  (<app>/tmp/restart.txt); the folder is mode 700.
- Every repair or failure is appended to ~/dcab_backup/guard.log and the exit
  code is 1, so cron reports it. The guard never deletes files; it only
  removes the empty folder a copy was moved out of.

Tests: run against a scratch home folder on the PC - healthy (exit 0, no
log), moved, renamed, deleted with a backup, two copies; then once on the
server, where it must exit 0 with nothing to do.
