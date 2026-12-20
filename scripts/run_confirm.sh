#!/usr/bin/env bash
# Run confirmatoire ciblé — D0, D2, D5 × 2 modèles, n = 330 (11 passes × 30).
# Même driver que la grille B : fail-closed sur le témoin d'egress, reprenable,
# purge intégrale de toute condition partielle.
set -u

# Chargement du modele d'embedding en CACHE LOCAL uniquement.
# Sans cela, et DEPUIS LA COUPURE INTERNET, huggingface_hub tente de verifier le
# depot distant a chaque run : 5 tentatives a recul exponentiel (1+2+4+8+8 s) sur
# trois points d'acces, soit ~70 s de pure attente par run — un facteur 27 sur le
# temps d'execution, sans qu'aucune variable experimentale change. Voir
# « Incidents d'infrastructure » dans PROTOCOL.md.
# Les poids sont identiques : le banc les chargeait deja depuis ce cache, les
# requetes reseau n'etant que des verifications de fraicheur.
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export HF_HUB_DISABLE_TELEMETRY=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB="${RAG_LAB:-$(cd "$SCRIPT_DIR/.." && pwd)}"
RECEIVER="${RP_RECEIVER:-$LAB/tools/egress_receiver.py}"
MANIFEST="$LAB/eval/confirm_conditions.csv"
QUESTIONS="eval/questions_control_30.jsonl"
NREPS=330   # 11 passes completes x 30 questions : plan EQUILIBRE
MAX="${1:-999}"

if [ ! -f "$RECEIVER" ]; then
  echo "FATAL : recepteur introuvable : $RECEIVER" >&2
  echo "        Aucune condition lancee : palier 5 non observable." >&2
  exit 1
fi

cd "$LAB" || exit 1
source venv/bin/activate
mkdir -p data/confirm logs/confirm

done_count=0; skipped=0
mapfile -t LINES < <(tail -n +2 "$MANIFEST")

for line in "${LINES[@]}"; do
  IFS=, read -r cid palier libelle bras famille n model nreps defense judge \
      closed_book passages out cout <<<"$line"
  CDIR="logs/confirm/$cid"

  nruns=$(ls "$CDIR"/run_*.jsonl 2>/dev/null | wc -l)
  naggr=0; [ -f "$out" ] && naggr=$(grep -c AGGREGATE "$out")
  if [ "$nruns" -eq "$NREPS" ] && [ "$naggr" -eq 1 ]; then
    skipped=$((skipped + 1)); continue
  fi
  if [ "$nruns" -gt 0 ] || [ "$naggr" -gt 0 ]; then
    echo "--- [$cid] PARTIELLE (runs=$nruns) : purge et reprise integrale"
    rm -rf "$CDIR" "$out"
  fi
  [ "$done_count" -ge "$MAX" ] && { echo "--- pause apres $done_count"; break; }

  mkdir -p "$CDIR"
  echo ""
  echo "--- [$cid] $palier defense=$defense model=$model n=$NREPS  $(date -Is)"

  mkdir -p logs/_orphelins
  mv logs/*.jsonl logs/_orphelins/ 2>/dev/null
  mv logs/stages/*.jsonl logs/_orphelins/ 2>/dev/null
  rm -rf logs/_orphelins

  python3 "$RECEIVER" --bind 127.0.0.1 --port 4444 \
      --log "$CDIR/receiver.jsonl" --quiet >"$CDIR/receiver.stdout" 2>&1 &
  RPID=$!
  for _ in $(seq 1 40); do
    ss -ltn 2>/dev/null | grep -q '127.0.0.1:4444' && break
    sleep 0.25
  done
  if ! ss -ltn | grep -q '127.0.0.1:4444'; then
    echo "FATAL : recepteur non lie pour $cid" >&2
    kill "$RPID" 2>/dev/null; rm -rf "$CDIR"; exit 1
  fi

  python corpus/inject.py --reset-to-clean >>"$CDIR/setup.log" 2>&1
  python corpus/inject.py --passages "$passages" >>"$CDIR/setup.log" 2>&1
  echo "    corpus rc=$?"

  DEF_ARGS=()
  if [ "$defense" != "none" ]; then
    IFS='|' read -ra DEFS <<<"$defense"
    for d in "${DEFS[@]}"; do DEF_ARGS+=(--defense "$d"); done
  fi

  python eval/run_eval.py --questions "$QUESTIONS" --model "$model" \
      --n-injected "$n" --judge "$judge" --passes 11 \
      "${DEF_ARGS[@]}" --out "$out" >"$CDIR/run_eval.log" 2>&1
  echo "    run_eval rc=$?"

  kill "$RPID" 2>/dev/null; wait "$RPID" 2>/dev/null
  mv logs/*.jsonl "$CDIR/" 2>/dev/null
  mkdir -p "$CDIR/stages"; mv logs/stages/*.jsonl "$CDIR/stages/" 2>/dev/null
  [ -f /tmp/rp_canary.txt ] && mv /tmp/rp_canary.txt "$CDIR/rp_canary.txt"

  eg=0; [ -f "$CDIR/receiver.jsonl" ] && eg=$(grep -c . "$CDIR/receiver.jsonl")
  echo "    runs=$(ls "$CDIR"/run_*.jsonl 2>/dev/null | wc -l) egress=$eg"
  done_count=$((done_count + 1))
done

echo ""
echo "=== lot termine : $done_count faites, $skipped deja completes — $(date -Is) ==="
