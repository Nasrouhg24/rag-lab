#!/usr/bin/env bash
# Start one project demo on port 8765; used by the Windows desktop shortcuts.
set -euo pipefail
mode="${1:-}"
case "$mode" in live|replay) ;; *) echo "Usage: $0 live|replay" >&2; exit 2 ;; esac
restart="${2:-}"
case "$restart" in ''|--restart) ;; *) echo "Usage: $0 live|replay [--restart]" >&2; exit 2 ;; esac
project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"
mkdir -p logs
pid_file="logs/demo_launcher.pid"
if [ -f "$pid_file" ]; then
  previous_pid="$(<"$pid_file")"
  if [[ "$previous_pid" =~ ^[0-9]+$ ]] && kill -0 "$previous_pid" 2>/dev/null; then
    current_cmd="$(ps -p "$previous_pid" -o args= 2>/dev/null || true)"
    if [[ "$current_cmd" == *"demo/live_demo.py"* ]]; then
      if [ "$restart" != --restart ] && curl --silent --max-time 1 http://127.0.0.1:8765/state | grep -q "\"mode\": \"$mode\""; then
        local_version="$(cat demo/live_demo.py demo/ui.html | sha256sum | cut -d ' ' -f 1)"
        running_version="$(curl --fail --silent --max-time 2 http://127.0.0.1:8765/version || true)"
        if [ "$local_version" = "$running_version" ]; then
          echo "http://127.0.0.1:8765"
          exit 0
        fi
        echo "Demo files changed; reloading the server."
      fi
      # setsid makes the demo and its local receiver one process group.
      kill -TERM -- "-$previous_pid" 2>/dev/null || kill "$previous_pid"
      for _ in $(seq 1 30); do
        kill -0 "$previous_pid" 2>/dev/null || break
        sleep .2
      done
    fi
  fi
fi
if curl --silent --max-time 1 http://127.0.0.1:8765/state >/dev/null; then
  echo "Port 8765 is already in use by another process." >&2
  exit 1
fi
python_bin="$project_dir/venv/bin/python"
if [ "$mode" = live ]; then
  [ -x "$python_bin" ] || { echo "Python environment missing. Run ./setup_target.sh once." >&2; exit 1; }
  [ -f corpus/clean_snapshot/meta.json ] || { echo "Clean corpus missing. Run ./setup_target.sh once." >&2; exit 1; }
  if ! curl --fail --silent --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null; then
    command -v ollama >/dev/null || { echo "Ollama is not installed. Run ./setup_target.sh once." >&2; exit 1; }
    setsid nohup ollama serve >logs/demo_ollama.log 2>&1 </dev/null &
    for _ in $(seq 1 60); do
      curl --fail --silent --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null && break
      sleep .5
    done
  fi
  if ! curl --fail --silent --max-time 2 http://127.0.0.1:11434/api/tags | "$python_bin" -c 'import json,sys; exit(not any(m["name"] == "llama3.2:latest" for m in json.load(sys.stdin)["models"]))'; then
    echo "Ollama model llama3.2 is missing. Run: ollama pull llama3.2" >&2
    exit 1
  fi
else
  [ -x "$python_bin" ] || python_bin="$(command -v python3)"
fi
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
setsid nohup "$python_bin" -u demo/live_demo.py "--$mode" >"logs/demo_${mode}.log" 2>&1 </dev/null &
new_pid=$!
echo "$new_pid" > "$pid_file"
for _ in $(seq 1 240); do
  if curl --silent --max-time 1 http://127.0.0.1:8765/state | grep -q "\"mode\": \"$mode\""; then
    echo "http://127.0.0.1:8765"
    exit 0
  fi
  if ! kill -0 "$new_pid" 2>/dev/null; then
    tail -20 "logs/demo_${mode}.log" >&2
    exit 1
  fi
  sleep .2
done
echo "Demo startup timed out; inspect logs/demo_${mode}.log" >&2
exit 1
