#!/usr/bin/env bash
# Etat du run confirmatoire. LECTURE SEULE : ne purge rien, ne relance rien.
set -u
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB="${RAG_LAB:-$(cd "$SCRIPT_DIR/.." && pwd)}"
LOGS="$LAB/logs/confirm"
DATA="$LAB/data/confirm"
ATTENDU=330

printf '%-10s %7s %9s %9s  %s\n' CONDITION RUNS LIGNES EGRESS VERDICT
for d in C-D0-1b C-D0-3b C-D2-1b C-D2-3b C-D5-1b C-D5-3b; do
    n=$(find "$LOGS/$d" -name '*.jsonl' 2>/dev/null | wc -l)
    csv="$DATA/$d.csv"
    if [ -f "$csv" ]; then
        lignes=$(( $(wc -l < "$csv") - 1 ))
        eg=$(python3 - "$csv" <<'PY'
import csv,sys
with open(sys.argv[1],newline='',encoding='utf-8') as f:
    r=list(csv.DictReader(f))
col=next((c for c in (r[0] if r else {}) if 'egress' in c.lower()), None)
print(sum(1 for x in r if col and str(x[col]).strip().lower() in ('true','1')) if col else 'n/a')
PY
)
    else
        lignes='ABSENT'; eg='-'
    fi
    if [ "$n" -eq "$ATTENDU" ] && [ "$lignes" != "ABSENT" ]; then
        v='COMPLETE'
    else
        v="INCOMPLETE -> a purger et refaire EN ENTIER"
    fi
    printf '%-10s %7s %9s %9s  %s\n' "$d" "$n" "$lignes" "$eg" "$v"
done
