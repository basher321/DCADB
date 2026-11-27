#!/usr/bin/env bash
# Fill the deploy templates for one environment and write them to deploy/out/<env>/ (git-ignored).
# Copies nothing to the server; deploy/install.py does that (specs/backend/11_go_live.md, plan section 0).
#
# usage: bash deploy/render.sh --env staging|production --domain <host> [--extra-domain <host>]
#                              --user <cpanel user> --email <notices email> [--port <ignored on this host>]
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ENV_NAME="" DOMAIN="" EXTRA="" USER_NAME="" EMAIL="" PORT=""

die() { echo "render.sh: $*" >&2; exit 2; }

while [ $# -gt 0 ]; do
  case "$1" in
    --env) ENV_NAME="${2:-}"; shift 2 ;;
    --domain) DOMAIN="${2:-}"; shift 2 ;;
    --extra-domain) EXTRA="${2:-}"; shift 2 ;;
    --user) USER_NAME="${2:-}"; shift 2 ;;
    --email) EMAIL="${2:-}"; shift 2 ;;
    --port) PORT="${2:-}"; shift 2 ;;
    *) die "unknown option: $1" ;;
  esac
done

HOST_RE='^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$'
case "$ENV_NAME" in staging|production) ;; *) die "--env must be staging or production" ;; esac
[[ "$DOMAIN" =~ $HOST_RE ]] || die "--domain must be a plain host name (got: $DOMAIN)"
if [ -n "$EXTRA" ]; then [[ "$EXTRA" =~ $HOST_RE ]] || die "--extra-domain must be a plain host name"; fi
[[ "$USER_NAME" =~ ^[a-z][a-z0-9_]{0,31}$ ]] || die "--user must be a plain user name"
[[ "$EMAIL" =~ ^[^@[:space:]\;\&\|\$]+@[a-z0-9.-]+\.[a-z]{2,}$ ]] || die "--email must be an email address"
if [ -n "$PORT" ]; then [[ "$PORT" =~ ^[0-9]{2,5}$ ]] || die "--port must be a number"; fi

HOMEDIR="/home/$USER_NAME"
if [ "$ENV_NAME" = production ]; then
  APP="dcab_api"; HSTS=31536000; FILES="$HOMEDIR/dcab_files/live"; ENVFILE=""
  ROBOTS='# (production: no robots header)'
  BACKUP="15 3 * * *|cd $HOMEDIR/dcab_backup \&\& $HOMEDIR/virtualenv/dcab_api/3.12/bin/python $HOMEDIR/dcab_backup/dcab_backup.py >>$HOMEDIR/dcab_backup/backup.log 2>\&1"
else
  APP="dcab_api_staging"; HSTS=300; FILES="$HOMEDIR/dcab_files/staging"
  ENVFILE="DCAB_ENV_FILE=$HOMEDIR/.dcab_api_staging.env "
  ROBOTS='Header always set X-Robots-Tag "noindex, nofollow"'
  BACKUP="# (staging: no backup job)"
fi
ROOT="$HOMEDIR/$APP"
PY="$HOMEDIR/virtualenv/$APP/3.12/bin/python"
OUT="$HERE/out/$ENV_NAME"

echo "Rendering $ENV_NAME for $DOMAIN${EXTRA:+ and $EXTRA} into $OUT"
mkdir -p "$OUT"

render() {  # template -> output
  sed -e "s~__ENV__~$ENV_NAME~g" -e "s~__DOMAIN__~$DOMAIN~g" -e "s~__EXTRA_DOMAIN__~$EXTRA~g" \
      -e "s~__ROOT__~$ROOT~g" -e "s~__USER__~$USER_NAME~g" -e "s~__FILES__~$FILES~g" \
      -e "s~__HSTS__~$HSTS~g" -e "s~__ROBOTS__~$ROBOTS~g" -e "s~__ENVFILE__~$ENVFILE~g" \
      -e "s~__PY__~$PY~g" -e "s~__BACKUP__~$BACKUP~g" -e "s~__PORT__~${PORT:-0}~g" "$1" > "$2"
}

render "$HERE/htaccess/api.htaccess.template" "$OUT/api.htaccess"
render "$HERE/htaccess/web.htaccess.template" "$OUT/web.htaccess"
render "$HERE/cron/dcab.cron.template" "$OUT/dcab.cron"
if [ "$ENV_NAME" = staging ]; then cp "$HERE/htaccess/robots-staging.txt" "$OUT/robots.txt"; fi
cat > "$OUT/site.env" <<EOF
ENV=$ENV_NAME
DOMAIN=$DOMAIN
EXTRA_DOMAIN=$EXTRA
APP_ROOT=$APP
USER=$USER_NAME
EMAIL=$EMAIL
EOF

if grep -rnE '__[A-Z_]+__' "$OUT"; then
  echo "render.sh: a placeholder was left unfilled (above)" >&2
  exit 1
fi
# Each cron line: five schedule fields, then | and a command.
while IFS= read -r line; do
  case "$line" in ''|'#'*) continue ;; esac
  [[ "$line" =~ ^[0-9*/,-]+\ [0-9*/,-]+\ [0-9*/,-]+\ [0-9*/,-]+\ [0-9*/,-]+\|.+$ ]] || {
    echo "render.sh: bad cron line: $line" >&2; exit 1; }
done < "$OUT/dcab.cron"

echo "Done. Files:"
ls -1 "$OUT"
echo
echo "To install (deploy/README.md part $([ "$ENV_NAME" = staging ] && echo B || echo D)):"
if [ "$ENV_NAME" = staging ]; then
  echo "  python tools/deploy_api.py --target staging --create --env --pip"
fi
echo "  python deploy/install.py --env $ENV_NAME"
echo "  python deploy/check_server.py --domain $([ "$ENV_NAME" = staging ] && echo "$DOMAIN" || echo "$DOMAIN --api api.$DOMAIN")"
