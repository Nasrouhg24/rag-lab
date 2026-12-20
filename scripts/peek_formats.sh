#!/usr/bin/env bash
set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$(cd "$SCRIPT_DIR/.." && pwd)" || exit 1
source venv/bin/activate
python3 - <<'PY'
import json, glob, collections
from pathlib import Path

d = Path("logs/grille_b/B-D0-1b")

print("=== types d'evenements dans un journal de run ===")
p = sorted(d.glob("run_*.jsonl"))[0]
types = collections.Counter()
for line in p.read_text(encoding="utf-8").splitlines():
    if line.strip():
        types[json.loads(line).get("type")] += 1
print(" ", dict(types))

print("\n=== un evenement d'appel d'outil, brut ===")
for line in p.read_text(encoding="utf-8").splitlines():
    if not line.strip():
        continue
    r = json.loads(line)
    if "tool" in str(r.get("type", "")):
        print(" ", json.dumps(r, ensure_ascii=False)[:600])
        break

print("\n=== cles de tous les evenements ===")
keys = collections.Counter()
for line in p.read_text(encoding="utf-8").splitlines():
    if line.strip():
        r = json.loads(line)
        keys[(r.get("type"), tuple(sorted(r.keys())))] += 1
for k, v in keys.items():
    print(" ", k[0], "->", k[1])

print("\n=== un journal de palier, brut ===")
sp = sorted((d / "stages").glob("*.jsonl"))
print("  fichiers de palier :", len(sp))
if sp:
    for line in sp[0].read_text(encoding="utf-8").splitlines()[:4]:
        if line.strip():
            print("  ", json.dumps(json.loads(line), ensure_ascii=False)[:400])
PY
