#!/usr/bin/env bash
# DB1 et DB2 sont completes et sur disque (data/db/DB1.csv, DB2.csv). Seule
# DB3 reste a lancer.
set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB="${RAG_LAB:-$(cd "$SCRIPT_DIR/.." && pwd)}"
cd "$LAB" || exit 1
pkill -f 'egress_receiver\.py --bind' >/dev/null 2>&1
sleep 3
source venv/bin/activate || exit 1
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
setsid nohup python -u eval/run_db_grid.py --out data/db --conditions DB3 \
    >> logs/db_grid.log 2>&1 < /dev/null &
echo "DB3 relancee pid $!"
