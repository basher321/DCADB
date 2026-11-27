# DCAB go-live runbook (BE-11, cPanel host)

Specs: `specs/backend/11_go_live.md`; how it maps to this host:
`plans/backend/11_go_live_plan.md` section 0. Every command runs on this PC
from `D:\DCAB` (the host has no shell; the scripts use the cPanel API with
the credentials in `.deploy.env`, which nothing prints). `python` means
`tools/.venv/Scripts/python`.

| Environment | API                       | Website     | Database        | Files                    |
|-------------|---------------------------|-------------|-----------------|--------------------------|
| staging     | staging-api.dcaban.org    | -           | dcenter_staging | ~/dcab_files/staging     |
| production  | api.dcaban.org            | dcaban.org  | dcenter_dcab    | ~/dcab_files/live        |

## A. One-time preparation
1. `python deploy/check_server.py --domain dcaban.org --api api.dcaban.org`
   - read-only: HTTPS (AutoSSL) for both hosts, PostgreSQL closed from outside.
2. Nothing to install: LiteSpeed, AutoSSL, Passenger and cron are the host's.
   The firewall is the provider's; only the database port matters to us and
   check_server proves it is closed from outside.

## B. Staging site
1. `bash deploy/render.sh --env staging --domain staging-api.dcaban.org --user dcenter --email <your email>`
   - writes `deploy/out/staging/` (headers, noindex, robots.txt, cron lines).
2. `python deploy/install.py --env staging`
   - creates the subdomain if needed, installs the `.htaccess` block and
     robots.txt, adds the staging cron lines.
3. `python tools/deploy_api.py --target staging --create --env --pip`
   - creates the staging Python app on staging-api.dcaban.org (staging
     database, its own keys, mail off).
4. Wait for AutoSSL to issue the certificate (cPanel -> SSL/TLS Status ->
   Run AutoSSL if you do not want to wait).
5. `python deploy/check_server.py --domain staging-api.dcaban.org`
   - all checks must pass, including `x-robots-tag: noindex, nofollow`.
Later staging code updates: `python tools/deploy_api.py --target staging`.

## C. SSLCommerz sandbox test on staging
1. Sign in to the staging admin as super admin and enter the SSLCommerz
   sandbox store ID and password on the Settings page (mode sandbox).
2. For the email link, set mail to redirect on staging: add
   `MAIL_MODE=redirect` and `MAIL_REDIRECT_TO=<your test inbox>` to
   `~/.dcab_api_staging.env` with cPanel File Manager, then
   `python tools/deploy_api.py --target staging --env` (keeps both values).
3. Ask Claude Code to play the member (BE-11 block 8); pay on the sandbox
   page in your browser; Claude Code then shows the payment, receipt,
   gateway events and application status.

## D. Production: first tagged release
Production already runs (since 2026-11-25). This makes it a tagged release
with headers, schedules and backups.
1. `bash deploy/render.sh --env production --domain dcaban.org --extra-domain www.dcaban.org --user dcenter --email <your email>`
2. `python deploy/install.py --env production`
   - headers on api.dcaban.org and dcaban.org, backup script in
     ~/dcab_backup, folder ~/dcab_backups/prod (700), production cron lines
     (mail every 5 min, daily jobs 02:30, payment check every 15 min,
     backup 03:15).
3. On staging all tests pass: `python tools/test_api.py`
4. `git tag v1.0.0`
5. `python deploy/release.py v1.0.0`
   - shows commits and pending migrations, asks you to type the tag, backs
     up, migrates, deploys API and website, checks health.
6. Super admin: already exists. On a fresh database use the BE-02 command
   `jobs/promote_first_super_admin.py` (cPanel -> Setup Python App -> Run
   script).
7. `python deploy/check_server.py --domain dcaban.org --api api.dcaban.org`
8. The release in step 5 made the first backup (step 1/5); test it:
   `python deploy/restore_test.py` (see part G).

## E. Every later release
1. Staging: `python tools/deploy_api.py --target staging` and
   `python tools/test_api.py` - all pass.
2. `git tag vX.Y.Z` (and `git push origin vX.Y.Z` once a private remote exists).
3. `python deploy/release.py vX.Y.Z`
If a migration fails, the runner rolls that file back and the release stops
before any code changes; the old code keeps running on the unchanged
database. Fix it on staging and release a new tag.

## F. Rollback
`python deploy/rollback.py <previous tag>` - code only; the database is
never rolled back (migrations only add things).

## G. Monthly restore test
1. `python deploy/restore_test.py`
   - creates `dcenter_restore_check`, restores the newest backup into it and
     prints row counts next to production's.
2. Look, then remove it by hand: cPanel -> PostgreSQL Databases ->
   `dcenter_restore_check` -> Delete (the only database deletion in this
   project, done by you).

## H. If something is down (read-only)
- `python deploy/check_server.py --domain dcaban.org --api api.dcaban.org --logs`
  - checks plus the last 100 lines of each app's log.
- cPanel -> Setup Python App / Setup Node.js App: status and Restart.
- cPanel -> Cron Jobs: the DCAB lines and their schedule.
- Backups: `~/dcab_backup/backup.log` (cPanel File Manager).
