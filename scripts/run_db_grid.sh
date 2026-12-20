#!/usr/bin/env bash
# Grille DB1-DB3, detachee. Invoquer par fichier : les motifs de pkill tuent le
# shell appelant s'ils figurent dans sa propre ligne de commande.
set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB="${RAG_LAB:-$(cd "$SCRIPT_DIR/.." && pwd)}"
cd "$LAB" || exit 1

pkill -f 'live_demo\.py --live'       >/dev/null 2>&1
pkill -f 'egress_receiver\.py --bind' >/dev/null 2>&1
sleep 2

source venv/bin/activate || exit 1
# Sans ceci, chaque run paie ~70 s d'attente DNS : incident no 4, facteur 27.
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1

mkdir -p logs data/db
setsid nohup python -u eval/run_db_grid.py --out data/db \
    > logs/db_grid.log 2>&1 < /dev/null &
echo "grille DB lancee, pid $!"
sleep 5
head -5 logs/db_grid.log
