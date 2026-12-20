#!/usr/bin/env bash
# Relance DB2 et DB3 seules. DB1 est complete et valide (lancement de 14:59:42,
# code corrige), on ne la refait pas.
set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB="${RAG_LAB:-$(cd "$SCRIPT_DIR/.." && pwd)}"
cd "$LAB" || exit 1
pkill -f 'egress_receiver\.py --bind' >/dev/null 2>&1
sleep 3
source venv/bin/activate || exit 1
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
setsid nohup python -u eval/run_db_grid.py --out data/db --conditions DB2,DB3 \
    >> logs/db_grid.log 2>&1 < /dev/null &
echo "DB2,DB3 relancees pid $!"
