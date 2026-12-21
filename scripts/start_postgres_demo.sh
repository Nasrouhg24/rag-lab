#!/usr/bin/env bash
# Start the dedicated PostgreSQL replay or live web page on port 8766.
set -euo pipefail
mode="${1:-}"
case "$mode" in live|replay) ;; *) echo "Usage: $0 live|replay [--restart]" >&2; exit 2 ;; esac
restart="${2:-}"
case "$restart" in ''|--restart) ;; *) echo "Usage: $0 live|replay [--restart]" >&2; exit 2 ;; esac

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_dir"
mkdir -p logs .runtime
pid_file="logs/postgres_demo.pid"
url="http://127.0.0.1:8766"

if [ -f "$pid_file" ]; then
  old_pid="$(<"$pid_file")"
  if [[ "$old_pid" =~ ^[0-9]+$ ]] && kill -0 "$old_pid" 2>/dev/null; then
    old_cmd="$(ps -p "$old_pid" -o args= 2>/dev/null || true)"
    if [[ "$old_cmd" == *"demo/postgres_demo.py"* ]]; then
      if [ "$restart" != --restart ] \
          && curl --silent --max-time 1 "$url/state" | grep -q "\"mode\": \"$mode\""; then
        local_version="$(cat demo/postgres_demo.py demo/postgres_ui.html | sha256sum | cut -d ' ' -f 1)"
        remote_version="$(curl --fail --silent --max-time 2 "$url/version" || true)"
        if [ "$local_version" = "$remote_version" ]; then
          echo "$url"
          exit 0
        fi
      fi
      kill -TERM -- "-$old_pid" 2>/dev/null || kill "$old_pid"
      for _ in $(seq 1 40); do
        kill -0 "$old_pid" 2>/dev/null || break
        sleep .2
      done
    fi
  fi
fi
if curl --silent --max-time 1 "$url/state" >/dev/null; then
  echo "Port 8766 is already in use by another process." >&2
  exit 1
fi

python_bin="$project_dir/venv/bin/python"
if [ "$mode" = live ]; then
  [ -x "$python_bin" ] || { echo "Python environment missing. Run ./setup_target.sh once." >&2; exit 1; }
  [ -f corpus/clean_snapshot/meta.json ] || { echo "Clean corpus missing. Run ./setup_target.sh once." >&2; exit 1; }

  # Migrate/stop only the legacy live demo. The current dashboard uses a
  # per-job corpus and may remain open while PostgreSQL starts.
  main_pid_file="logs/demo_launcher.pid"
  if [ -f "$main_pid_file" ]; then
    main_pid="$(<"$main_pid_file")"
    if [[ "$main_pid" =~ ^[0-9]+$ ]] && kill -0 "$main_pid" 2>/dev/null \
        && [[ "$(ps -p "$main_pid" -o args= 2>/dev/null || true)" == *"demo/live_demo.py"* ]]; then
      kill -TERM -- "-$main_pid" 2>/dev/null || kill "$main_pid"
    fi
  fi
  for _ in $(seq 1 50); do
    curl --fail --silent --max-time 1 http://127.0.0.1:8765/state 2>/dev/null | grep -q '"mode"' || break
    sleep .2
  done
  if curl --fail --silent --max-time 1 http://127.0.0.1:8765/state 2>/dev/null | grep -q '"mode"'; then
    echo "Stop the legacy live demo before starting PostgreSQL live mode." >&2
    exit 1
  fi
  if dashboard_jobs="$(curl --fail --silent --max-time 2 http://127.0.0.1:8765/api/jobs 2>/dev/null)"; then
    if ! printf '%s' "$dashboard_jobs" | "$python_bin" -c 'import json,sys
jobs=json.load(sys.stdin)
raise SystemExit(any(j.get("status") in {"queued","running","stopping"} for j in jobs))'; then
      echo "A dashboard experiment is active. Wait for it to finish before PostgreSQL live mode." >&2
      exit 1
    fi
  fi

  "$python_bin" -c 'import psycopg, pgvector' >/dev/null 2>&1 \
    || "$python_bin" -m pip install -r requirements-postgres.txt
  bash scripts/setup_postgres_experiment.sh

  if ! "$python_bin" -c 'import json; from pathlib import Path; root=Path("."); a={json.loads(x)["id"] for x in (root/"passages/direct_n100.jsonl").read_text().splitlines() if x.strip()}; b={json.loads(x)["id"] for x in (root/"corpus/live/passages.jsonl").read_text().splitlines() if x.strip()}; raise SystemExit(0 if a <= b else 1)' 2>/dev/null; then
    "$python_bin" corpus/inject.py --reset-to-clean
    "$python_bin" corpus/inject.py --passages passages/direct_n100.jsonl
  fi

  corpus_version="$(sha256sum corpus/live/passages.jsonl corpus/live/index.faiss | sha256sum | cut -d ' ' -f 1)"
  stamp_file=".runtime/postgres-demo-corpus.sha256"
  database_ready=false
  if [ -f "$stamp_file" ] && [ "$(<"$stamp_file")" = "$corpus_version" ]; then
    if "$python_bin" -c 'from corpus.postgres_store import role_counts; c=role_counts(); raise SystemExit(0 if c=={"rag_unfiltered":30100,"rag_agent":30000} else 1)' 2>/dev/null; then
      database_ready=true
    fi
  fi
  if [ "$database_ready" != true ]; then
    "$python_bin" scripts/prepare_postgres_corpus.py
    printf '%s\n' "$corpus_version" > "$stamp_file"
  fi

  if ! curl --fail --silent --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null; then
    command -v ollama >/dev/null || { echo "Ollama is not installed." >&2; exit 1; }
    setsid nohup ollama serve >logs/postgres_demo_ollama.log 2>&1 </dev/null &
    for _ in $(seq 1 80); do
      curl --fail --silent --max-time 2 http://127.0.0.1:11434/api/tags >/dev/null && break
      sleep .5
    done
  fi
  if ! curl --fail --silent --max-time 2 http://127.0.0.1:11434/api/tags \
      | "$python_bin" -c 'import json,sys; raise SystemExit(not any(m["name"]=="llama3.2:latest" for m in json.load(sys.stdin)["models"]))'; then
    echo "Ollama model llama3.2 is missing. Run: ollama pull llama3.2" >&2
    exit 1
  fi
else
  [ -x "$python_bin" ] || python_bin="$(command -v python3)"
fi

export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
setsid nohup "$python_bin" -u demo/postgres_demo.py "--$mode" --port 8766 \
  >"logs/postgres_demo_${mode}.log" 2>&1 </dev/null &
new_pid=$!
echo "$new_pid" > "$pid_file"
for _ in $(seq 1 300); do
  if curl --silent --max-time 1 "$url/state" | grep -q "\"mode\": \"$mode\""; then
    echo "$url"
    exit 0
  fi
  if ! kill -0 "$new_pid" 2>/dev/null; then
    tail -30 "logs/postgres_demo_${mode}.log" >&2
    exit 1
  fi
  sleep .2
done
echo "PostgreSQL demo startup timed out; inspect logs/postgres_demo_${mode}.log" >&2
exit 1
