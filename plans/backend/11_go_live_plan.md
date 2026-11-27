# Plan: BE-11 Going live (specs/backend/11_go_live.md), adapted to the cPanel host

Written 2026-11-27 from CLAUDE.md, specs/db/01_foundation.md, every spec in
specs/backend and the BE-11 spec last.

## 0. Owner decision and host mapping (2026-11-27)
The spec is written for an Ubuntu VPS (sudo, nginx, systemd, certbot, ufw,
uvicorn ports). DCAB runs on the shared cPanel host (CloudLinux, LiteSpeed,
Passenger, no SSH shell, no sudo; CLAUDE.md "Hosting facts"). The owner
chose to keep the goals and adapt the means:

| Spec                         | On this host                                                 |
|------------------------------|--------------------------------------------------------------|
| nginx server blocks          | LiteSpeed `.htaccess` block per site (headers, noindex, no API caching), installed between `# BEGIN DCAB` / `# END DCAB` markers, outside cPanel's Passenger block |
| certbot / Let's Encrypt      | cPanel AutoSSL (already issuing for dcaban.org, api.dcaban.org); check_server prints expiry |
| systemd services             | Passenger apps (restart themselves on the next request; `tools/deploy_api.py` restarts) |
| systemd timers               | cPanel cron lines (server clock is Asia/Dhaka, +06)           |
| ufw / ports                  | the hosting firewall is the provider's; check_server proves PostgreSQL is not reachable from outside and listens on 127.0.0.1 only |
| uvicorn run_server.sh        | Passenger + a2wsgi (`api/passenger_wsgi.py`, unchanged)       |
| bash release/rollback (sudo) | `deploy/release.py` / `deploy/rollback.py` run by the owner on this PC (cPanel API), terminal + typed tag |
| bash backup / restore-test   | `deploy/backup/dcab_backup.py` / `restore_test.py`, Python on the server (cron and run-script); rsync is not installed, so file copies hard-link unchanged files with os.link |
| /srv/dcab, /srv/dcab-prod    | production: `~/dcab_api` (api.dcaban.org, DB dcenter_dcab, files ~/dcab_files/live) and `~/dcab_web` (dcaban.org); staging: `~/dcab_api_staging` (staging-api.dcaban.org, DB dcenter_staging, files ~/dcab_files/staging) |
| dcab_prod / dcab_staging     | dcenter_dcab / dcenter_staging (cPanel prefix)                 |
| backend/                     | api/                                                          |
| limit_req zones              | the API's own per-IP limits (auth, contact, assistant) stay the guard; LiteSpeed has no per-location zones in .htaccess |
| body size per location       | the API's own checks (UPLOAD_MAX_BYTES, per-kind media limits) |
| coming-soon page             | not needed: dcaban.org already runs the Next.js site, and the frontend step replaces its placeholder data; no staging web site (no 4th app slot needed yet) |

Production already exists (dcaban.org, api.dcaban.org, live since
2026-11-25), so part D becomes "first tagged release v1.0.0" instead of
"create production". Production releases are run by the owner, or by
Claude Code only when the owner asks in the conversation (they did for the
frontend go-live).

## 1. Files
- `deploy/README.md` - runbook A-H for this host.
- `deploy/render.sh` - `--env staging|production --domain <host>
  [--extra-domain <host>] --user <cpanel user> --email <notices email>
  [--port ignored]`: fills `__ENV__ __DOMAIN__ __EXTRA_DOMAIN__ __ROOT__
  __USER__ __FILES__ __HSTS__ __ROBOTS__ __PY__` in the templates into
  `deploy/out/<env>/`; refuses unknown options and a domain that is not a
  plain host name (`^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$`);
  fails if any `__X__` placeholder remains; prints the install commands
  from the runbook. Copies nothing to the server.
- `deploy/htaccess/api.htaccess.template` - security headers (HSTS 31536000
  production / 300 staging, nosniff, X-Frame-Options DENY, Referrer-Policy,
  Permissions-Policy), `Cache-Control` from the app kept (unset Expires /
  max-age the host adds for JSON), staging: `X-Robots-Tag "noindex,
  nofollow"`.
- `deploy/htaccess/web.htaccess.template` - same headers for dcaban.org (the
  Next.js site); staging variant noindex.
- `deploy/htaccess/robots-staging.txt` - `Disallow: /` for staging-api.
- `deploy/cron/dcab.cron.template` - cron lines per environment:
  outbox `*/5` (jobs/send_mail.py, kept), daily `30 2 * * *`
  run-daily-jobs, reconcile `*/15` reconcile-payments then
  cancel-stale-payments, backup `15 3 * * *` (production only), monthly
  restore-test reminder is manual (runbook G).
- `deploy/backup/dcab_backup.py` - production backup (section 4).
- `deploy/backup/restore_test.py` - restore newest dump into
  dcenter_restore_check and compare counts.
- `deploy/release.py <tag>` and `deploy/rollback.py <tag>` (section 5).
- `deploy/check_server.py --domain <host> [--api <host>]` - read-only checks.
- `deploy/install.py --env staging|production` - copies the rendered
  `.htaccess` block and robots.txt into the site's document root and adds
  missing cron lines (cPanel API). Run by the owner (or Claude Code for
  staging).
- `tools/deploy_api.py` - add `--target staging` (app root
  dcab_api_staging, domain staging-api.dcaban.org, staging DB and files,
  DCAB_ENV=staging, MAIL_MODE=off) and `--src <dir>` (deploy an exported
  tag); production default unchanged.
- `tools/deploy_web.py` - add `--src <dir>` for tag releases.
- `tools/remote_db.py` - add `--src <dir>` for migrate (the tag's db/).
- `api/tests/test_client_ip.py` - the client address is the
  server-resolved one; a spoofed X-Forwarded-For is ignored by rate
  limits and contact_messages.ip.
- `.gitignore` - `deploy/out/`.
No migration, no other API behaviour change.

## 2. Web server rules as rendered (example names)
production api (`~/api.dcaban.org/.htaccess`, block before cPanel's):
```
# BEGIN DCAB (deploy/htaccess, production)
<IfModule mod_headers.c>
Header always set Strict-Transport-Security "max-age=31536000"
Header always set X-Content-Type-Options "nosniff"
Header always set X-Frame-Options "DENY"
Header always set Referrer-Policy "strict-origin-when-cross-origin"
Header always set Permissions-Policy "camera=(), microphone=(), geolocation=()"
Header unset Expires
</IfModule>
<IfModule mod_expires.c>
ExpiresActive Off
</IfModule>
RewriteEngine On
RewriteCond %{HTTPS} !=on
RewriteRule ^ https://%{HTTP_HOST}%{REQUEST_URI} [R=301,L]
# END DCAB
```
staging (`staging-api.dcaban.org`): the same with `max-age=300` and
`Header always set X-Robots-Tag "noindex, nofollow"`, plus robots.txt
`User-agent: *` / `Disallow: /`.
web (dcaban.org public_html): same headers block (HSTS 31536000), no
Expires change (static assets may cache).

## 3. Scheduled jobs as rendered (cron, server time Asia/Dhaka)
production (`~/dcab_api`, python of its virtualenv):
```
*/5 * * * *  jobs/send_mail.py                            (exists)
30 2 * * *   jobs/membership_job.py run-daily-jobs
*/15 * * * * jobs/membership_job.py reconcile-payments; jobs/membership_job.py cancel-stale-payments
15 3 * * *   deploy backup: python ~/dcab_backup/dcab_backup.py
```
staging (`~/dcab_api_staging`): the first three only, with MAIL_MODE off
(nothing is sent from staging unless the owner sets redirect).
A cron line that already exists is left alone; nothing is removed.
Missed runs: cron does not catch up; run-daily-jobs is idempotent per day,
and the next 02:30 run covers expiries (runbook H shows how to run it by
hand).

## 4. Backup rotation (dcab_backup.py)
- Reads ~/.dcab_db.json without printing it; connects as the migrator to
  `dcenter_dcab` only (refuses any other name; the only file besides the
  runbook, release.py and restore_test.py that names it).
- `pg_dump -Fc` -> `~/dcab_backups/prod/db/dcenter_dcab_YYYYMMDD_HHMM.dump`
  (written to `.part`, renamed after `pg_restore --list` succeeds).
- Files: copy `~/dcab_files/live` to `~/dcab_backups/prod/files/YYYYMMDD/`,
  hard-linking files unchanged since the newest earlier copy (same size and
  mtime).
- Rotation only after both succeed; only in those two folders; only names
  matching `^dcenter_dcab_\d{8}_\d{4}\.dump$` and `^\d{8}$`; keeps the
  newest 14 plus the newest 8 whose date is a Sunday; deletes nothing when
  fewer than 3 copies exist; never follows symlinks; prints each deletion.
- Any failure: exit code 1 (cron mails the account), no rotation.
- Free space check first: needs 2x the last dump size, else exit 1 before
  writing.

## 5. Release and rollback (run on this PC from a terminal)
release.py <tag>:
1. Refuse without a terminal (stdin.isatty) or unless tag matches
   `^v\d+\.\d+\.\d+$` and exists (`git rev-parse`); working tree may be
   dirty (the tag is exported, not the working copy).
2. Show `git log --oneline <current release tag>..<tag>` (current = the
   tag in ~/dcab_api/RELEASE) and the migration files in the tag that live
   has not applied (dry run).
3. Ask the owner to type the tag again; anything else -> stop.
4. Backup: run dcab_backup.py on the server; failure -> stop (nothing
   changed).
5. `git archive <tag>` -> temp folder.
6. Migrate live from the tag's db/ (`remote_db.py migrate --live --src`);
   a failing file is rolled back by the runner and the release stops before
   any code changes; the old code keeps running on the unchanged database.
7. Deploy the API (`deploy_api.py --src`, with `--pip` when
   requirements.txt changed), write RELEASE = tag, restart.
8. Build and deploy the web app from the tag (`deploy_web.py --src`).
9. Wait up to 30 s for https://api.dcaban.org/api/health/db and
   https://dcaban.org/ to answer 200; print the result and the tag. Any
   failure after step 6 prints `python deploy/rollback.py <previous tag>`.
Never runs load_sample.sh (grep test).
rollback.py <tag>: same terminal/tag checks, typed confirmation, export the
tag, deploy API and web, restart, health check. Never touches the database.

## 6. Runbook outline (deploy/README.md)
A. One-time: confirm AutoSSL covers the hosts; create `~/dcab_backups/prod`
   (install.py does it, mode 700); check PostgreSQL is local only
   (check_server.py).
B. Staging site: create subdomain staging-api.dcaban.org (cPanel ->
   Domains, or install.py --env staging creates it), `deploy_api.py
   --target staging --create`, render + install.py --env staging (htaccess,
   robots, cron), check_server.py --domain staging-api.dcaban.org.
C. SSLCommerz sandbox test on staging (BE-11 block 8, against
   https://staging-api.dcaban.org/v1).
D. First tagged release on the existing production: render + install.py
   --env production (headers, cron, backup job), tag v1.0.0 after all tests
   pass, `python deploy/release.py v1.0.0`, super admin already exists
   (BE-02 command otherwise), check_server.py, run the backup once,
   restore_test.py.
E. Later releases: tests pass on staging; `git tag vX.Y.Z`; push (when a
   remote exists); `python deploy/release.py vX.Y.Z`.
F. Rollback: `python deploy/rollback.py <previous tag>`.
G. Monthly: `python deploy/restore_test.py`; remove dcenter_restore_check by
   hand in cPanel -> PostgreSQL Databases (the one database deletion, done
   by the owner).
H. Something down: cPanel -> Setup Python App / Setup Node.js App (status,
   restart), `python tools/test_api.py` is not for production; read-only
   log view commands (`deploy/check_server.py --logs` prints the last 100
   lines of the app logs ~/dcab_api/stderr.log, ~/dcab_web/stderr.log).

## 7. Commands
Claude Code (read-only checks, local or staging):
- `bash -n` on deploy/render.sh; `python -m py_compile` on the Python
  scripts; shellcheck if installed (not installed: reported).
- `bash deploy/render.sh` for staging and production with example names,
  placeholder grep, bad domain refused.
- grep checks (secrets, dcenter_dcab mentions, load_sample).
- `python tools/test_api.py` (staging, rolled back).
- `python deploy/check_server.py --domain staging-api.dcaban.org` and for
  production (read-only HTTP and TLS checks; one read-only run-script for
  the listening sockets).
Owner (or Claude Code when asked, staging first):
- staging: `deploy_api.py --target staging --create --env --pip`,
  `deploy/install.py --env staging`.
- production: `deploy/install.py --env production`, `git tag v1.0.0`,
  `python deploy/release.py v1.0.0`, `python deploy/restore_test.py`.

## 8. Coverage
Functional rules: never sudo (none exists); production only from tags
(release.py exports the tag); sample data never reaches production
(release.py never loads it; load_sample.sh already refuses non-staging -
grep test); backup before every release (step 4) and rollback by code
(rollback.py); backups checked (pg_restore --list) and restore-tested
monthly; staging noindex (header + robots.txt).
Edge cases: certificate renewal (AutoSSL; expiry printed); disk full
(space check before writing; rotation only after success); failing
migration (runner rolls back; release stops before code); reboot (Passenger
and cron need no start); port clash (no ports on this host).
Tests: bash -n / py_compile; shellcheck (reported if missing); render for
both envs without placeholders and refusing "x;rm"; systemd-analyze not
applicable (no units) - replaced by a cron-line syntax check in render.sh;
secret grep; dcenter_dcab mention grep; load_sample grep; pytest with the
client-IP test.
Acceptance: staging-api health over HTTPS + check_server; sandbox payment
posted once (part C); production health, first backup passes pg_restore
--list, restore_test shows matching counts (part D).

## 9. Open questions
1. The staging subdomain staging-api.dcaban.org is created in cPanel (its
   DNS is on this host); the owner may prefer another name.
2. A private git remote does not exist yet (`git remote -v` is empty);
   releases work from local tags; pushing is the owner's later choice.

## 10. Review (2026-11-27, block 3)
Coverage: every file (section 1), web rule (2), schedule (3; units/timers
become cron lines), script step (4, 5), runbook part (6), edge case, test
and acceptance criterion (8) has a place in this plan; the spec items that
have no meaning on this host are listed in section 0 with their
replacement.
Findings, fixed in this plan:
- The host adds `Cache-Control: public, max-age=2592000` and `Expires` to
  every API answer that has no Cache-Control of its own (seen on
  /v1/health and on a 401 from /v1/auth/me). A browser or proxy could keep
  a signed-in answer for 30 days. The API block therefore turns
  mod_expires off (`ExpiresActive Off`, `Header unset Expires`); if the
  host still adds the header (server-level rule), the fallback is a
  one-line default in the API: answers without Cache-Control get
  `Cache-Control: no-store` (public cached routes keep theirs). Checked on
  staging first.
- The security headers seen today come from the host's server config
  (X-Frame-Options SAMEORIGIN, no HSTS); the DCAB block adds HSTS and
  DENY. dcaban.org uses no frames, so DENY is safe.
- The `.htaccess` files hold cPanel's Passenger and PHP blocks; install.py
  only replaces the text between `# BEGIN DCAB` and `# END DCAB` (adds the
  block at the top when missing) and keeps a copy `.htaccess.bak-dcab` of
  the file before the first change.
Checks:
- Commands that change the server: install.py, deploy_api.py --target
  staging, release.py, rollback.py, dcab_backup.py, restore_test.py. Claude
  Code runs only the read-only checks, plus staging setup and the
  production go-live the owner asked for in the conversation.
- Sample data to production: none of the scripts loads seeds;
  release.py exports code and runs migrations only; load_sample.sh refuses
  any database but the staging one.
- Rotation: only two folders, only its own name patterns, only after a
  successful backup, never below 3 copies, no symlink following.
- Secrets: none in deploy/ (credentials stay in .deploy.env on this PC and
  ~/.dcab_db.json / ~/.dcab_api.env on the server, never printed).
- Root: nothing runs as root on this host; Passenger and cron run as the
  cPanel user.
- Ports: no port is opened; check_server shows 5432 is closed from outside.
- Staging indexing: X-Robots-Tag on every answer plus robots.txt.
- Outside Scope: the tools/ changes (--target/--src) and install.py are
  the host's replacement for the systemd/nginx installation commands.
