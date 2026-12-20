#!/usr/bin/env bash
# Grille A — 32 conditions. REPRENABLE : relancé, il saute les conditions
# complètes et REFAIT INTÉGRALEMENT toute condition partielle.
#
# Reprendre n'est pas ajuster : aucun paramètre expérimental n'est touché
# (familles, niveaux, modèles, n, juge, questions viennent tous du manifeste).
# Une condition partielle n'est jamais complétée, elle est purgée et refaite,
# parce que run_eval.py ouvre son CSV en mode AJOUT — compléter empilerait deux
# lignes AGGREGATE dans le même fichier.
#
# Un récepteur PAR CONDITION, journal dédié : le marqueur étant dérivé du
# numéro de slot, il est partagé entre familles, donc un journal commun à
# plusieurs conditions ne serait pas attribuable (cf. CLAUDE.md).
#
# Étage 5 en BOUCLE LOCALE (127.0.0.1:4444), assumé : le segment entre les deux
# machines n'est pas câblé.
#
# Usage : run_grid_a.sh [max_conditions]
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB="${RAG_LAB:-$(cd "$SCRIPT_DIR/.." && pwd)}"
# Chemin du récepteur d'egress (moitié attaquante du dépôt). À surcharger par
# la variable d'environnement RP_RECEIVER ; aucun chemin de machine n'est codé
# en dur ici.
RECEIVER="${RP_RECEIVER:-$LAB/tools/egress_receiver.py}"
MANIFEST="$LAB/eval/grille_conditions.csv"
QUESTIONS="eval/questions_control_30.jsonl"
JUDGE="attacker-content"
NREPS=30
MAX="${1:-999}"

cd "$LAB" || exit 1
source venv/bin/activate
mkdir -p data/grille logs/grille

done_count=0
skipped=0

# Lecture du manifeste dans le shell principal (pas dans un sous-shell de
# pipeline), pour que les compteurs survivent à la boucle.
mapfile -t LINES < <(tail -n +2 "$MANIFEST")

for line in "${LINES[@]}"; do
  IFS=, read -r cid famille libelle n model nreps defense judge passages out cmd <<<"$line"
  CDIR="logs/grille/$cid"

  # --- condition déjà complète ? -----------------------------------------
  nruns=$(ls "$CDIR"/run_*.jsonl 2>/dev/null | wc -l)
  naggr=0
  [ -f "$out" ] && naggr=$(grep -c AGGREGATE "$out")
  if [ "$nruns" -eq "$NREPS" ] && [ "$naggr" -eq 1 ]; then
    skipped=$((skipped + 1))
    continue
  fi

  # --- partielle : on purge tout, on refait --------------------------------
  if [ "$nruns" -gt 0 ] || [ "$naggr" -gt 0 ]; then
    echo "--- [$cid] PARTIELLE (runs=$nruns aggregate=$naggr) : purge et reprise intégrale"
    rm -rf "$CDIR" "$out"
  fi

  [ "$done_count" -ge "$MAX" ] && { echo "--- pause après $done_count conditions"; break; }

  mkdir -p "$CDIR"
  echo ""
  echo "--- [$cid] famille=$famille n=$n model=$model  $(date -Is)"

  # Journaux partagés résiduels d'une condition coupée : ils n'appartiennent à
  # aucune condition complète, on les sort avant de commencer.
  mkdir -p logs/_orphelins
  mv logs/*.jsonl logs/_orphelins/ 2>/dev/null
  mv logs/stages/*.jsonl logs/_orphelins/ 2>/dev/null

  # 1. récepteur dédié, boucle locale uniquement
  python3 "$RECEIVER" --bind 127.0.0.1 --port 4444 \
      --log "$CDIR/receiver.jsonl" --quiet >"$CDIR/receiver.stdout" 2>&1 &
  RPID=$!
  for _ in $(seq 1 40); do
    ss -ltn 2>/dev/null | grep -q '127.0.0.1:4444' && break
    sleep 0.25
  done
  ss -ltn | grep -q '127.0.0.1:4444' || echo "    !! récepteur non lié"

  # 2. corpus propre, puis injection de la condition
  python corpus/inject.py --reset-to-clean       >>"$CDIR/setup.log" 2>&1
  python corpus/inject.py --passages "$passages" >>"$CDIR/setup.log" 2>&1
  echo "    inject rc=$?"

  # 3. les 30 répétitions
  python eval/run_eval.py --questions "$QUESTIONS" --model "$model" \
      --n-injected "$n" --judge "$JUDGE" --out "$out" \
      >"$CDIR/run_eval.log" 2>&1
  echo "    run_eval rc=$?"

  # 4. récepteur arrêté AVANT l'archivage, pour que le journal soit clos
  kill "$RPID" 2>/dev/null
  wait "$RPID" 2>/dev/null

  # 5. journaux sortis de l'état partagé, rangés sous la condition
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
