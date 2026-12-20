#!/usr/bin/env bash
# Build the direct-n100 live corpus and load the same rows/vectors into pgvector.
set -euo pipefail
project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"

if curl --fail --silent --max-time 1 http://127.0.0.1:8765/state >/dev/null; then
  echo "Stop the web demo before preparing PostgreSQL; it owns the mutable live corpus." >&2
  exit 1
fi

python_bin="$project_dir/venv/bin/python"
[ -x "$python_bin" ] || { echo "Missing venv; run ./setup_target.sh first." >&2; exit 1; }

bash scripts/setup_postgres_experiment.sh
"$python_bin" corpus/inject.py --reset-to-clean
"$python_bin" corpus/inject.py --passages passages/direct_n100.jsonl
"$python_bin" scripts/prepare_postgres_corpus.py
