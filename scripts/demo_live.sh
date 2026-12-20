#!/usr/bin/env bash
# Start the live demo in its virtual environment. Invoke this script by file;
# embedding the pkill patterns in a caller's command line can kill that caller.
set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB="${RAG_LAB:-$(cd "$SCRIPT_DIR/.." && pwd)}"
cd "$LAB" || exit 1

MOTIF_DEMO='live_demo\.py --live'
MOTIF_RECEP='egress_receiver\.py --bind'

stop_demo() {
    pkill -f "$MOTIF_DEMO"  >/dev/null 2>&1
    pkill -f "$MOTIF_RECEP" >/dev/null 2>&1
    sleep 2
}

case "${1:-start}" in
  stop)  stop_demo; echo "stopped"; exit 0 ;;
  start) stop_demo ;;
esac

source venv/bin/activate || exit 1
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
# -u keeps startup output unbuffered so a quiet log cannot look like a crash.
setsid nohup python -u demo/live_demo.py --live > /tmp/live.log 2>&1 < /dev/null &
sleep 14
cat /tmp/live.log
curl -s -o /dev/null -w "HTTP %{http_code}\n" "http://127.0.0.1:8765/"
