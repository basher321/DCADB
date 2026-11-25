#!/usr/bin/env bash
# Apply db/migrations/*.sql on the server (staging by default; --live for dcenter_dcab).
# Backs up first; each migration runs in one transaction (5s lock, 60s statement timeout).
# Usage: bash db/migrate.sh [--dry-run] [--live]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
exec "$ROOT/tools/.venv/Scripts/python" "$ROOT/tools/remote_db.py" migrate "$@"
