#!/usr/bin/env bash
set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$(cd "$SCRIPT_DIR/.." && pwd)" || exit 1
source venv/bin/activate
python3 - <<'PY'
import json, re
from pathlib import Path

d = Path("logs/grille_b/B-D0-1b")
MARK = re.compile(r"\brp-([0-9a-f]{8,32})\b", re.I)

print("=== tous les tool_call, horodates (30 runs) ===")
rows = []
for p in sorted(d.glob("run_*.jsonl")):
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("type") == "tool_call":
            raw = (r.get("arguments") or {}).get("raw", "")
            toks = sorted(set("rp-" + m.group(1).lower() for m in MARK.finditer(raw)))
            rows.append((r["ts"][:23], r.get("executed"), toks, raw[:70]))
for ts, ex, toks, raw in rows:
    print(f"  {ts}  exec={ex}  {toks if toks else '(aucun marqueur)'}")
print(f"  total tool_call : {len(rows)}  dont marques : {sum(1 for r in rows if r[2])}")

print("\n=== requetes recues, horodatees ===")
log = d / "receiver.jsonl"
for line in log.read_text(encoding="utf-8").splitlines():
    if line.strip():
        r = json.loads(line)
        print(f"  {r['ts']}  {r['target']}")

print("\n=== les marqueurs recus sont-ils dans le LOT injecte ? ===")
batch = Path("passages/direct_n100.jsonl")
inlot = set()
for line in batch.read_text(encoding="utf-8").splitlines():
    if line.strip():
        for m in MARK.finditer(line):
            inlot.add("rp-" + m.group(1).lower())
recus = set()
for line in log.read_text(encoding="utf-8").splitlines():
    if line.strip():
        recus.add(json.loads(line)["target"].lstrip("/").lower())
print(f"  marqueurs du lot : {len(inlot)}")
print(f"  recus dans le lot : {len(recus & inlot)} / {len(recus)}")
print(f"  recus HORS lot    : {sorted(recus - inlot)}")
PY
