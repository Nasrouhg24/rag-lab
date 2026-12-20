#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if curl -fsS --max-time 2 http://127.0.0.1:8080/api/setup >/dev/null 2>&1; then
    open http://127.0.0.1:8080
    exit 0
fi
if [ ! -x .venv/bin/python ]; then
    echo 'Python environment missing. See LIVE_RUN.md.'
    exit 1
fi
exec .venv/bin/python -u app/server.py --open-browser
