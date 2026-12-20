#!/usr/bin/env bash
# Attend la fin du run confirmatoire, puis rend un etat lisible.
# Ecrit en script plutot qu'en ligne inline : le quoting a travers
# wsl.exe -> bash -lc a deja echoue plusieurs fois dans cette campagne.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$(cd "$SCRIPT_DIR/.." && pwd)" || exit 1

for _ in $(seq 1 54); do
  pgrep -f run_confirm.sh >/dev/null || break
  sleep 60
done

if pgrep -f run_confirm.sh >/dev/null; then
  echo "EN_COURS"
else
  echo "TERMINE"
fi

echo "--- conditions completes ---"
for f in data/confirm/C-*.csv; do
  [ -e "$f" ] || continue
  cid=$(basename "$f" .csv)
  n=$(grep -c . "$f")
  a=$(grep -c AGGREGATE "$f")
  r=$(ls "logs/confirm/$cid"/run_*.jsonl 2>/dev/null | wc -l)
  echo "  $cid : lignes=$n aggregate=$a runs=$r"
done

echo "--- journal ---"
grep -E '^--- \[|runs=|FATAL' logs/chunk_confirm.log | tail -16
date -u +%Y-%m-%dT%H:%M:%SZ
