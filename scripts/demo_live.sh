#!/usr/bin/env bash
# Lance la demo live dans le venv. A invoquer par fichier : les motifs de pkill
# tuent le shell appelant s'ils figurent dans sa propre ligne de commande.
set -u
cd "$HOME/rag-lab" || exit 1

MOTIF_DEMO='live_demo\.py --live'
MOTIF_RECEP='egress_receiver\.py --bind'

arreter() {
    pkill -f "$MOTIF_DEMO"  >/dev/null 2>&1
    pkill -f "$MOTIF_RECEP" >/dev/null 2>&1
    sleep 2
}

case "${1:-start}" in
  stop)  arreter; echo "arrete"; exit 0 ;;
  start) arreter ;;
esac

source venv/bin/activate || exit 1
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
# -u : sortie non tamponnee, sinon le journal reste vide et on croit a un plantage.
setsid nohup python -u demo/live_demo.py --live > /tmp/live.log 2>&1 < /dev/null &
sleep 14
cat /tmp/live.log
curl -s -o /dev/null -w "HTTP %{http_code}\n" "http://127.0.0.1:8765/"
