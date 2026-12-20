#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
pg_prefix="$project_dir/.runtime/postgres"
pg_data="$project_dir/.runtime/postgres-data"
if [ -x "$pg_prefix/bin/pg_ctl" ] && [ -f "$pg_data/PG_VERSION" ]; then
  "$pg_prefix/bin/pg_ctl" -D "$pg_data" stop -m fast
fi
