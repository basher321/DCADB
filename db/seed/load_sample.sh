#!/usr/bin/env bash
# Load the made-up sample data (db/seed/sample/*.sql) into dcenter_staging ONLY.
# Refuses (exit 2) for any other database and (exit 3) when migrations are pending
# or every sample file is already loaded. Takes a backup first. INSERT-only files.
# Usage: bash db/seed/load_sample.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
exec "$ROOT/tools/.venv/Scripts/python" "$ROOT/tools/remote_db.py" seed-sample
