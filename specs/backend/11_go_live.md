# BE-11 Going live: web server, services, schedules, backups, releases

Purpose
Make DCAB reachable over HTTPS as two separate sites on the same server -
staging (the working copy, sample data) and production (released versions,
real data) - with the backend, email sender and jobs running as services,
nightly backups that are tested, a real SSLCommerz sandbox test, and a safe
release routine, while Claude Code only writes and checks files and never
runs sudo or touches production.

Scope
Exactly these files and changes, nothing else:
- deploy/README.md                      the runbook (section Runbook).
- deploy/render.sh                      fills the templates below for one
                                        environment and writes the results
                                        to deploy/out/<env>/ (git-ignored).
- deploy/nginx/dcab.conf.template       one server block set per
                                        environment.
- deploy/nginx/coming-soon/index.html   simple page in the reference style
                                        (logo text, navy and green, "Website
                                        coming soon").
- deploy/systemd/dcab-api@.service.template, dcab-outbox@.service.template,
  dcab-daily@.service.template, dcab-daily@.timer.template,
  dcab-reconcile@.service.template, dcab-reconcile@.timer.template,
  dcab-backup.service.template, dcab-backup.timer.template
- deploy/backup/dcab-backup.sh          production backup with rotation.
- deploy/backup/restore-test.sh         restores the newest backup into a
                                        new database dcab_restore_check and
                                        compares row counts.
- deploy/release.sh                     production release, run by me.
- deploy/rollback.sh                    code rollback to a tag, run by me.
- deploy/check-server.sh                read-only security and health
                                        checks.
- backend/run_server.sh                 production-style start (used by the
                                        service): uvicorn on 127.0.0.1,
                                        --proxy-headers
                                        --forwarded-allow-ips 127.0.0.1,
                                        --workers 1, no reload.
- backend/app/core/request_id.py or the place that reads the client IP: use
  the proxy-resolved client address, and a test for it.
- .gitignore: deploy/out/.
No change to any migration, spec or other backend behaviour. Claude Code
does not run sudo, systemctl, nginx, certbot, ufw, release.sh, rollback.sh,
dcab-backup.sh or restore-test.sh; it only writes them and checks them with
the read-only checks in Tests.

Contract
1. Layout on the server
   staging:     code /srv/dcab (this working copy), env /srv/dcab/.env,
                database dcab_staging, files /srv/dcab-files/staging,
                API port 8100.
   production:  code /srv/dcab-prod (a separate git clone, always on a
                release tag), env /srv/dcab-prod/.env, database dcab_prod,
                files /srv/dcab-files/production, API port 8200,
                DCAB_ENV=production.
   backups:     /var/backups/dcab/prod/{db,files}/ (owned by the service
                user, mode 700).
   Services run as the normal Linux user that owns /srv/dcab (named in
   render.sh with --user), never as root.
2. render.sh --env staging|production --domain <name> [--extra-domain
   <name>] --user <linux user> --email <letsencrypt email>
   - Replaces __ENV__, __DOMAIN__, __EXTRA_DOMAIN__, __PORT__, __ROOT__,
     __USER__, __FILES__ in the templates; refuses unknown options; refuses
     a domain that is not a plain host name; writes to deploy/out/<env>/;
     prints the exact sudo commands for me to copy (from the runbook) with
     the right file names. It does not copy anything into /etc.
   - After rendering, no __ placeholder may remain (it checks and fails if
     one does).
3. nginx (one file per environment)
   - Port 80: only the ACME challenge path and a 301 to https.
   - Port 443: certificates from /etc/letsencrypt/live/<domain>/; TLS 1.2
     and 1.3 only; HSTS max-age 31536000 (production only; staging 300);
     X-Content-Type-Options nosniff; X-Frame-Options DENY;
     Referrer-Policy strict-origin-when-cross-origin; Permissions-Policy
     camera=(), microphone=(), geolocation=().
   - location /api/ -> proxy_pass http://127.0.0.1:<port>; proxy headers
     Host, X-Forwarded-For, X-Forwarded-Proto, X-Request-ID ($request_id);
     proxy_read_timeout 60s; client_max_body_size 10m; except
     /api/v1/admin/media (210m, read timeout 300s) and the two upload
     routes that take 25 MB PDFs (30m).
   - limit_req zone for /api/v1/auth/ (10 per second per IP, burst 20) and
     /api/v1/assistant/ and /api/v1/contact (5 per second, burst 10).
   - location / -> the coming-soon page for now (the frontend step will
     replace this block).
   - Staging only: X-Robots-Tag "noindex, nofollow" and a robots.txt that
     disallows everything, so search engines never list staging.
   - Access logs without query strings.
4. systemd (templates with the environment as the instance name, for
   example dcab-api@production)
   - dcab-api@: runs backend/run_server.sh with DCAB_ENV_FILE set to the
     env's .env; Restart=always, RestartSec=3; NoNewPrivileges=yes,
     PrivateTmp=yes, ProtectSystem=strict with ReadWritePaths for the env's
     files folder only, ProtectHome=yes (the code is in /srv).
   - dcab-outbox@: runs python -m app.cli send-outbox (loop) the same way;
     Restart=always.
   - dcab-daily@.timer: OnCalendar=*-*-* 02:30:00 Asia/Dhaka,
     Persistent=true -> run-daily-jobs.
   - dcab-reconcile@.timer: every 15 minutes -> reconcile-payments then
     cancel-stale-payments.
   - dcab-backup.timer: OnCalendar=*-*-* 03:15:00 Asia/Dhaka,
     Persistent=true -> dcab-backup.sh (production only).
5. dcab-backup.sh (production only; run by systemd or by me)
   - Reads the production env file without printing it; connects as
     dcab_migrator; refuses unless the database name is dcab_prod (this is
     the one script allowed to name it, because it is run only by me or my
     timer).
   - pg_dump --format=custom to db/dcab_prod_<YYYYMMDD_HHMM>.dump, then
     checks it with pg_restore --list; rsync of /srv/dcab-files/production
     to files/current/ with --link-dest to the previous copy into
     files/<YYYYMMDD>/ (hard links, so unchanged files take no space).
   - Rotation, the only deleting in this whole project: inside
     /var/backups/dcab/prod/db and files only, keep the newest 14 daily and
     the newest 8 Sunday copies; it deletes only names matching its own
     pattern (dcab_prod_*.dump and 8-digit date folders), never anything
     else, and never when fewer than 3 copies exist.
   - Exits non-zero on any failure, so systemd shows it failed.
6. restore-test.sh (monthly, by me): creates database dcab_restore_check
   (refuses if it exists), restores the newest dump into it, prints row
   counts of the main tables next to dcab_prod's counts, and leaves the
   database for me to look at; the runbook tells me how to remove it by
   hand.
7. release.sh <tag> (production, by me, from a terminal)
   - Refuses without a terminal; refuses unless <tag> is vMAJOR.MINOR.PATCH
     and exists; shows the commits between the current and the new tag and
     the migration files that will be applied; asks me to type the tag
     again.
   - Steps: backup (dcab-backup.sh); git checkout the tag in
     /srv/dcab-prod; pip install -r requirements.txt into the production
     venv; db/migrate.sh with the production env file (which itself asks me
     to type the database name); db/seed/load_reference.sh with the
     production env; restart dcab-api@production and dcab-outbox@production
     (sudo systemctl, it asks for my password); wait up to 30 seconds for
     https://<prod domain>/api/health/db; print the result and the release
     tag. Any failure stops the script and prints the rollback command.
   - Never runs db/seed/load_sample.sh.
8. rollback.sh <tag>: checks out an earlier tag, reinstalls requirements,
   restarts the two production services, checks health. It never touches
   the database (migrations only add things, so older code still works).
9. check-server.sh (read-only; Claude Code may run it on staging)
   - Lists listening ports and fails if anything other than 22, 80, 443 and
     the local ports (5432, 8100, 8200 on 127.0.0.1 only) listens publicly.
   - Checks PostgreSQL listens on localhost only (ss output).
   - Calls https://<domain>/api/health and /api/health/db for the given
     domain and prints status codes and the security headers.
   - Prints the certificate expiry date.
10. Client IP: behind nginx, the backend reads the client address from
   X-Forwarded-For only because uvicorn trusts 127.0.0.1; rate limits and
   contact_messages.ip use that address.

Runbook (deploy/README.md) - plain steps in this order, each with the exact
command and one line on what it does:
A. One-time server preparation: install nginx and certbot (sudo apt), create
   /var/backups/dcab/prod, /srv/dcab-files/production; firewall: allow
   22, 80, 443 only (ufw), check PostgreSQL listen_addresses is localhost.
B. Staging site: render, copy nginx file, nginx -t, reload, certbot
   certonly --webroot, reload; copy and enable dcab-api@staging,
   dcab-outbox@staging, dcab-daily@staging.timer,
   dcab-reconcile@staging.timer; set PUBLIC_BASE_URL and
   CORS_ALLOWED_ORIGINS in /srv/dcab/.env to the https staging address;
   restart; check-server.sh.
C. SSLCommerz sandbox test on staging (see block 8 of the step file).
D. Production first time: create the production database with the DB-01
   bootstrap and -v dbname=dcab_prod; set the two passwords; clone the repo
   to /srv/dcab-prod; make its venv; write /srv/dcab-prod/.env (DCAB_ENV=
   production, DCAB_EXPECTED_DB=dcab_prod, production files folder, live
   or sandbox SSLCommerz, MAIL_MODE as I choose); render and install the
   production nginx and services and the backup timer; first release with
   release.sh v1.0.0; create the production super admin with the BE-02
   command; check-server.sh.
E. Every later release: on staging all tests pass; git tag vX.Y.Z; push;
   release.sh vX.Y.Z on the server.
F. Rollback: rollback.sh <previous tag>.
G. Monthly: restore-test.sh; then how to remove dcab_restore_check by hand
   (the one DROP DATABASE in this project, typed by me).
H. If something is down: commands to see service status and the last 100
   log lines for each service, read-only.

Functional rules
- Claude Code never runs sudo, systemctl, nginx, certbot, ufw or any
  production script, and never reads either .env file.
- Production runs only tagged releases from its own folder, database and
  files; staging and production share nothing except the server.
- Sample data can never reach production: release.sh never loads it and
  load_sample.sh refuses any database except dcab_staging.
- Every release takes a backup first and can be rolled back by code
  without touching the database.
- Backups are checked right after they are made and tested monthly by a real
  restore.
- Staging is hidden from search engines.

Edge cases
- Certificate renewal: certbot's own timer renews; check-server.sh shows the
  expiry date.
- Backup disk full: dcab-backup.sh fails before rotating, so old copies are
  kept.
- A release migration fails: migrate.sh rolls that file back and stops;
  release.sh stops before restarting, so the old code keeps running on the
  unchanged database; the runbook says to fix on staging and release a new
  tag.
- The server reboots: services and timers start by themselves; a missed
  daily job runs at boot because of Persistent=true.
- Port 8100 or 8200 used by something else: render.sh accepts --port and the
  runbook says how to pick another.

Non-functional rules
- No secret, password or private key in any file in deploy/.
- Scripts start with #!/usr/bin/env bash and set -euo pipefail, never use
  set -x, and print what they are about to do before doing it.
- Plain ASCII except the coming-soon page (UTF-8), LF line endings, no
  byte-order mark; scripts executable.

Tests (all read-only; Claude Code runs them on staging)
- bash -n on every script in deploy/ and backend/run_server.sh.
- shellcheck on every script, if shellcheck is already installed (do not
  install it; say if it is missing).
- render.sh for staging and production with example names writes files with
  no __ placeholders; a bad domain like "x;rm" is refused.
- systemd-analyze verify on the rendered unit files (no sudo needed); report
  any warning.
- grep shows no password, secret or key value in deploy/ and deploy/out/.
- grep shows release.sh never calls load_sample.sh, and only
  dcab-backup.sh, restore-test.sh, release.sh and the runbook mention
  dcab_prod.
- pytest: the client-IP test passes and all earlier tests still pass.

Acceptance criteria
- All tests above pass.
- After I follow runbook parts A and B: https://<staging>/api/health/db
  answers ok over HTTPS; check-server.sh passes on staging; the services
  restart by themselves after I stop one with sudo systemctl kill (my test).
- After part C: one real sandbox payment is posted exactly once with its
  receipt.
- After part D: production answers https://<prod>/api/health/db, the first
  backup file exists and passes pg_restore --list, and restore-test.sh shows
  matching row counts.

Assumptions
- Ubuntu server with systemd, PostgreSQL on the same server, and DNS for
  both addresses pointing at it.
- One backend process per environment is enough for 5,000 members; more
  processes would need a shared rate limiter later.
- Off-server copies of backups (another server or cloud storage) are
  strongly recommended; that is my choice and a later step.
- The frontend step will add the Next.js service and replace the
  coming-soon location.
