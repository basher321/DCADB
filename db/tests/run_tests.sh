#!/usr/bin/env bash
# Run the SQL tests in one directory against the staging database on the server.
# Usage: bash db/tests/run_tests.sh db/tests/02_users_auth_audit
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
[ $# -eq 1 ] || { echo "usage: $0 <test dir>" >&2; exit 2; }
exec "$ROOT/tools/.venv/Scripts/python" "$ROOT/tools/remote_db.py" test "$(basename "$1")"
