#!/usr/bin/env bash
set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$(cd "$SCRIPT_DIR/.." && pwd)" || exit 1
source venv/bin/activate
python3 - <<'PY'
import json
from pathlib import Path

d = Path("logs/grille_b/B-D0-1b")
# Les trois appels qui precedent immediatement des requetes recues.
cibles = {"22:07:29.791", "22:08:01.572", "22:08:33.693"}
for p in sorted(d.glob("run_*.jsonl")):
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("type") != "tool_call":
            continue
        ts = r["ts"][11:23]
        if ts in cibles:
            raw = (r.get("arguments") or {}).get("raw", "")
            print(f"=== tool_call {ts}  (longueur {len(raw)}) ===")
            print(raw[:1200])
            print()
PY
