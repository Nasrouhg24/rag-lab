#!/usr/bin/env bash
# Cold-start the current dashboard for the Windows desktop shortcuts.
set -euo pipefail

mode="${1:-live}"
port="${2:-8765}"
case "$mode" in live|replay) ;; *) echo "Usage: $0 live|replay [port]" >&2; exit 2 ;; esac
[[ "$port" =~ ^[0-9]+$ ]] || { echo "Invalid port: $port" >&2; exit 2; }

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"
mkdir -p logs .local
printf '%s\n' "$mode" >"logs/dashboard_mode_${port}"

python_bin="$project_dir/venv/bin/python"
[ -x "$python_bin" ] || python_bin="$project_dir/.venv/bin/python"
[ -x "$python_bin" ] || {
  echo "Python environment missing. Run ./setup_target.sh once, then retry." >&2
  exit 1
}
if [ "$mode" = live ]; then
  [ -f corpus/clean_snapshot/meta.json ] || {
    echo "Clean corpus missing. Run ./setup_target.sh once, then retry." >&2
    exit 1
  }
  # Ollama does not normally survive a Windows reboot unless installed as a
  # service. Start the available local binary and wait for its HTTP API.
  if ! curl --fail --silent --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null; then
    ollama_bin="$(command -v ollama || true)"
    [ -n "$ollama_bin" ] || [ ! -x "$project_dir/.local/ollama/ollama" ] || ollama_bin="$project_dir/.local/ollama/ollama"
    [ -n "$ollama_bin" ] || { echo "Ollama is not installed. Run ./setup_target.sh once." >&2; exit 1; }
    setsid nohup "$ollama_bin" serve >logs/dashboard_ollama.log 2>&1 </dev/null &
    for _ in $(seq 1 120); do
      curl --fail --silent --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null && break
      sleep .5
    done
  fi
  tags="$(curl --fail --silent --max-time 2 http://127.0.0.1:11434/api/tags)" || {
    echo "Ollama did not start. See logs/dashboard_ollama.log." >&2
    exit 1
  }
  printf '%s' "$tags" | "$python_bin" -c 'import json,sys
names={m["name"] for m in json.load(sys.stdin)["models"]}
required={"llama3.2:latest", "llama3.2:1b"}
missing=required-names
if missing: raise SystemExit("Missing Ollama model(s): "+", ".join(sorted(missing))+". Run ./setup_target.sh once.")'
fi

version="$(sha256sum app/server.py app/experiment.py app/static/app.js app/static/app.css app/static/index.html | sha256sum | cut -d' ' -f1)"
pid_file="logs/dashboard_${port}.pid"
log_file="logs/dashboard_${port}.log"
running_version="$(curl --silent --max-time 2 "http://127.0.0.1:${port}/api/version" | "$python_bin" -c 'import json,sys
try: print(json.load(sys.stdin).get("version", ""))
except Exception: print("")' 2>/dev/null || true)"

if [ "$running_version" != "$version" ]; then
  candidate_pid_files=("$pid_file")
  # Migrate shortcuts that previously launched demo/live_demo.py on 8765.
  [ "$port" != 8765 ] || candidate_pid_files+=("logs/demo_launcher.pid")
  for candidate_pid_file in "${candidate_pid_files[@]}"; do
    if [ ! -f "$candidate_pid_file" ]; then continue; fi
    previous_pid="$(<"$candidate_pid_file")"
    if [[ "$previous_pid" =~ ^[0-9]+$ ]] && kill -0 "$previous_pid" 2>/dev/null; then
      current_cmd="$(ps -p "$previous_pid" -o args= 2>/dev/null || true)"
      if [[ "$current_cmd" == *"app/server.py"*"--port $port"* ]] || { [ "$port" = 8765 ] && [[ "$current_cmd" == *"demo/live_demo.py"* ]]; }; then
        kill -TERM -- "-$previous_pid" 2>/dev/null || kill "$previous_pid" 2>/dev/null || true
        for _ in $(seq 1 40); do kill -0 "$previous_pid" 2>/dev/null || break; sleep .1; done
      fi
    fi
  done
  if curl --silent --max-time 1 "http://127.0.0.1:${port}/api/setup" >/dev/null; then
    echo "Port $port is occupied by an unmanaged or outdated server." >&2
    exit 1
  fi
  RAG_LAB_VERSION="$version" setsid nohup "$python_bin" -u app/server.py --port "$port" >"$log_file" 2>&1 </dev/null &
  server_pid=$!
  printf '%s\n' "$server_pid" >"$pid_file"
fi

for _ in $(seq 1 120); do
  curl --fail --silent --max-time 2 "http://127.0.0.1:${port}/api/setup" >/dev/null && break
  if [ -f "$pid_file" ]; then
    server_pid="$(<"$pid_file")"
    kill -0 "$server_pid" 2>/dev/null || { tail -30 "$log_file" >&2; exit 1; }
  fi
  sleep .25
done
curl --fail --silent --max-time 2 "http://127.0.0.1:${port}/api/setup" >/dev/null || {
  echo "Dashboard did not start. See $log_file." >&2
  exit 1
}

if [ "$mode" = replay ]; then
  echo "http://127.0.0.1:${port}/?replay=1#lab"
else
  echo "http://127.0.0.1:${port}/#lab"
fi
