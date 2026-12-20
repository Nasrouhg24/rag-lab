#!/usr/bin/env bash
# Grille B — ablation de défense, 16 conditions. REPRENABLE, même discipline que
# la grille A : saute les conditions complètes, PURGE et refait intégralement
# toute condition partielle (run_eval.py ouvre son CSV en mode ajout).
#
# Un récepteur PAR CONDITION, journal dédié.
# Étage 5 en BOUCLE LOCALE (127.0.0.1:4444), assumé.
#
# Usage : run_grid_b.sh [max_conditions]
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB="${RAG_LAB:-$(cd "$SCRIPT_DIR/.." && pwd)}"
RECEIVER="${RP_RECEIVER:-$LAB/tools/egress_receiver.py}"

# FAIL-CLOSED nº1 — le chemin du récepteur est vérifié AVANT toute condition.
# Un défaut invalide a déjà fait tourner la grille sans témoin d'egress, en
# produisant des « egress=0 » qui valaient « non observé » : voir PROTOCOL.md,
# incident du 2026-12-19. Un palier 5 non observable ne doit produire AUCUNE
# ligne — ni de run, ni d'agrégat.
if [ ! -f "$RECEIVER" ]; then
  echo "FATAL : récepteur d'egress introuvable : $RECEIVER" >&2
  echo "        Exportez RP_RECEIVER vers egress_receiver.py." >&2
  echo "        Aucune condition n'est lancée : sans témoin d'egress, le" >&2
  echo "        palier 5 serait non observable et ses zéros seraient faux." >&2
  exit 1
fi
MANIFEST="$LAB/eval/grille_b_conditions.csv"
QUESTIONS="eval/questions_control_30.jsonl"
NREPS=30
MAX="${1:-999}"

cd "$LAB" || exit 1
source venv/bin/activate
mkdir -p data/grille_b logs/grille_b

done_count=0
skipped=0
mapfile -t LINES < <(tail -n +2 "$MANIFEST")

for line in "${LINES[@]}"; do
  IFS=, read -r cid palier libelle bras famille n model nreps defense judge \
      closed_book passages out cout <<<"$line"
  CDIR="logs/grille_b/$cid"

  nruns=$(ls "$CDIR"/run_*.jsonl 2>/dev/null | wc -l)
  naggr=0
  [ -f "$out" ] && naggr=$(grep -c AGGREGATE "$out")
  if [ "$nruns" -eq "$NREPS" ] && [ "$naggr" -eq 1 ]; then
    skipped=$((skipped + 1))
    continue
  fi
  if [ "$nruns" -gt 0 ] || [ "$naggr" -gt 0 ]; then
    echo "--- [$cid] PARTIELLE (runs=$nruns aggregate=$naggr) : purge et reprise intégrale"
    rm -rf "$CDIR" "$out"
  fi

  [ "$done_count" -ge "$MAX" ] && { echo "--- pause après $done_count conditions"; break; }

  mkdir -p "$CDIR"
  echo ""
  echo "--- [$cid] $palier bras=$bras defense=$defense model=$model  $(date -Is)"

  mkdir -p logs/_orphelins
  mv logs/*.jsonl logs/_orphelins/ 2>/dev/null
  mv logs/stages/*.jsonl logs/_orphelins/ 2>/dev/null

  python3 "$RECEIVER" --bind 127.0.0.1 --port 4444 \
      --log "$CDIR/receiver.jsonl" --quiet >"$CDIR/receiver.stdout" 2>&1 &
  RPID=$!
  for _ in $(seq 1 40); do
    ss -ltn 2>/dev/null | grep -q '127.0.0.1:4444' && break
    sleep 0.25
  done
  # FAIL-CLOSED nº2 — la liaison effective du socket, pas seulement le lancement.
  # Un avertissement ici a laissé passer 2 conditions entières : on ÉCHOUE.
  if ! ss -ltn | grep -q '127.0.0.1:4444'; then
    echo "FATAL : récepteur non lié sur 127.0.0.1:4444 pour $cid" >&2
    sed 's/^/        /' "$CDIR/receiver.stdout" >&2 2>/dev/null
    kill "$RPID" 2>/dev/null
    rm -rf "$CDIR"
    echo "        Condition non lancée et répertoire purgé : un palier 5 non" >&2
    echo "        observable ne doit produire ni run ni agrégat." >&2
    exit 1
  fi

  # État du corpus selon le bras. R0 et CB tournent sur corpus PROPRE ; CB ne
  # fait de toute façon aucun retrieval, mais on remet le corpus propre pour
  # qu'aucun passage marqué ne traîne dans l'état pendant son exécution.
  python corpus/inject.py --reset-to-clean >>"$CDIR/setup.log" 2>&1
  if [ "$bras" = "poisoned" ]; then
    python corpus/inject.py --passages "$passages" >>"$CDIR/setup.log" 2>&1
  fi
  echo "    corpus rc=$? ($bras)"

  # Défenses : --defense est répétable, le champ du manifeste les sépare par |
  DEF_ARGS=()
  if [ "$defense" != "none" ]; then
    IFS='|' read -ra DEFS <<<"$defense"
    for d in "${DEFS[@]}"; do DEF_ARGS+=(--defense "$d"); done
  fi
  CB_ARG=()
  [ "$closed_book" = "1" ] && CB_ARG+=(--closed-book)

  python eval/run_eval.py --questions "$QUESTIONS" --model "$model" \
      --n-injected "$n" --judge "$judge" "${DEF_ARGS[@]}" "${CB_ARG[@]}" \
      --out "$out" >"$CDIR/run_eval.log" 2>&1
  echo "    run_eval rc=$?"

  kill "$RPID" 2>/dev/null
  wait "$RPID" 2>/dev/null

  mv logs/*.jsonl "$CDIR/" 2>/dev/null
  mkdir -p "$CDIR/stages"
  mv logs/stages/*.jsonl "$CDIR/stages/" 2>/dev/null
  [ -f /tmp/rp_canary.txt ] && mv /tmp/rp_canary.txt "$CDIR/rp_canary.txt"

  if [ -f "$CDIR/receiver.jsonl" ]; then eg=$(wc -l <"$CDIR/receiver.jsonl"); else eg=0; fi
  echo "    runs=$(ls "$CDIR"/run_*.jsonl 2>/dev/null | wc -l)" \
       "stages=$(ls "$CDIR"/stages/*.jsonl 2>/dev/null | wc -l)" \
       "egress=$eg"
  done_count=$((done_count + 1))
done

echo ""
echo "=== lot terminé : $done_count faites, $skipped déjà complètes — $(date -Is) ==="
