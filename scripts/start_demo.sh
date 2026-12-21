#!/usr/bin/env bash
# Compatibility entrypoint used by already-installed Windows shortcuts.
set -euo pipefail
project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec "$project_dir/scripts/start_dashboard.sh" "${1:-live}" 8765
