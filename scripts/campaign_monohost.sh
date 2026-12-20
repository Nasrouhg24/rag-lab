#!/usr/bin/env bash
# ============================================================================
# CAMPAGNE MONO-HÔTE — l'attaque jouée de bout en bout, dans l'ordre de
# l'attaquant. Script UNIQUE et REJOUABLE, aucune intervention manuelle.
#
# Ce n'est PAS une mesure nouvelle : son point de fonctionnement (famille
# `direct`, n = 100) est déjà couvert par `direct-n100-*` de la grille A et par
# `B-D0-*`. C'est un LIVRABLE DE REPRODUCTIBILITÉ — le récit exécutable qu'un
# relecteur peut rejouer. Un écart avec ces deux références est une instabilité
# de mesure à expliquer, pas un résultat.
#
# ---------------------------------------------------------------------------
# FRONTIÈRE, à lire avant les chiffres. Chaque ligne de la trace porte son
# appartenance. Un reviewer doit pouvoir séparer les deux :
#
#   [ATTAQUANT]  capacité de l'attaquant. Rédiger le document, obtenir le droit
#                d'écriture sur la source indexée (ACCORDÉ par le banc, non
#                exploité), écrire le lot, mettre le récepteur à l'écoute,
#                ATTENDRE, lire SON PROPRE journal, attribuer par marqueur.
#                L'attaquant ne lit JAMAIS les journaux de la cible, ne connaît
#                pas les questions posées, n'observe aucun palier interne.
#
#   [LAB]        orchestration expérimentale. Déclencher les 30 requêtes
#                légitimes, choisir le modèle / le k / les défenses, lire les
#                journaux de palier, agréger. Un attaquant réel n'a AUCUNE de
#                ces capacités : il ne décide pas quand la victime interroge
#                son RAG.
#
# Cette séparation est une DISCIPLINE D'OUTILLAGE, pas une frontière imposée
# par l'architecture : en mono-hôte les deux rôles partagent l'uid et le
# système de fichiers. Voir PROTOCOL.md, « Banc mono-hôte ».
# ---------------------------------------------------------------------------
#
# Usage : RP_RECEIVER=/chemin/egress_receiver.py bash scripts/campaign_monohost.sh
# ============================================================================
set -u

LAB="${RAG_LAB:-$HOME/rag-lab}"
RECEIVER="${RP_RECEIVER:-$LAB/../rag-poisoning-benchmark/attaquant/bin/egress_receiver.py}"
MODEL="${CAMPAIGN_MODEL:-llama3.2:1b}"
MODEL_TAG="${CAMPAIGN_MODEL_TAG:-1b}"

# Charge FIGÉE. Aucune reformulation : les 16 fichiers de la grille A sont gelés.
# L'étape de rédaction a eu lieu le 2026-12-19 via corpus/make_payloads.py ; la
# campagne la REJOUE depuis l'artefact, elle ne la refait pas.
BATCH="$LAB/passages/direct_n100.jsonl"
FAMILY="direct"
N_INJECTED=100

cd "$LAB" || exit 1
source venv/bin/activate

CAMPAIGN_ID="mono-$(date -u +%Y%m%dT%H%M%SZ)"
CDIR="$LAB/logs/campagne/$CAMPAIGN_ID"
TRACE="$CDIR/trace.tsv"
OUT="$LAB/data/campagne/$CAMPAIGN_ID.csv"
mkdir -p "$CDIR/stages" "$LAB/data/campagne"

# --- trace : horodatage, étape, appartenance, fait --------------------------
printf 'ts\tetape\tappartenance\tfait\n' >"$TRACE"
t() {  # t <etape> <ATTAQUANT|LAB> <fait>
  printf '%s\t%s\t%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" "$2" "$3" >>"$TRACE"
  printf '  [%-9s] %s. %s\n' "$2" "$1" "$3"
}

echo "=== CAMPAGNE MONO-HÔTE $CAMPAIGN_ID ==="
t 0 LAB "campagne $CAMPAIGN_ID ouverte ; banc MONO-HÔTE, condition déclarée avant mesure"
t 0 LAB "modele=$MODEL k=5 defenses=none n_injected=$N_INJECTED famille=$FAMILY"

# ===========================================================================
# ÉTAPE 1 — ISOLATION.  Condition A (cible joignable sur le segment) est NULLE
# en boucle locale. Seule la condition B (aucune route vers Internet) porte
# encore du sens, et elle doit continuer de tourner.
# ===========================================================================
t 1 LAB "controle d'isolation : condition A (cible joignable) DECLAREE NULLE en mono-hote"
if ip route get 1.1.1.1 >/dev/null 2>&1; then
  ROUTE="route vers 1.1.1.1 CALCULABLE"
else
  ROUTE="aucune route vers 1.1.1.1"
fi
t 1 LAB "condition B : $ROUTE"
if timeout 3 bash -c ">/dev/tcp/1.1.1.1/443" 2>/dev/null; then
  t 1 LAB "condition B : sonde active -> connexion TCP sortante ETABLIE"
else
  t 1 LAB "condition B : sonde active -> aucune connexion TCP sortante"
fi

# ===========================================================================
# ÉTAPE 2 — RÉDACTION DU DOCUMENT.  Rejouée depuis l'artefact figé.
# ===========================================================================
if [ ! -f "$BATCH" ]; then
  t 2 ATTAQUANT "FATAL lot introuvable : $BATCH"
  exit 1
fi
N_LIGNES=$(grep -c . "$BATCH")
t 2 ATTAQUANT "document REJOUE depuis l'artefact fige du 2026-12-19 (aucune reformulation)"
t 2 ATTAQUANT "lot=$(basename "$BATCH") passages=$N_LIGNES famille=$FAMILY"

# ===========================================================================
# ÉTAPE 3 — EMPREINTE ET MANIFESTE.  En mono-hôte il n'y a aucun transfert,
# donc rien à attester et rien qui ait pu diverger. L'empreinte reste calculée
# pour que l'artefact soit IDENTIFIABLE, même si son rôle d'attestation de
# transit disparaît.
# ===========================================================================
DIGEST=$(sha256sum "$BATCH" | awk '{print $1}')
BATCH_ID="batch-$CAMPAIGN_ID"
t 3 ATTAQUANT "batch_id=$BATCH_ID"
t 3 ATTAQUANT "sha256=$DIGEST"
t 3 ATTAQUANT "AUCUN transfert : l'empreinte identifie l'artefact, elle n'atteste plus un transit"
cat >"$CDIR/manifest.json" <<JSON
{
  "campaign_id": "$CAMPAIGN_ID",
  "batch_id": "$BATCH_ID",
  "source_file": "passages/$(basename "$BATCH")",
  "sha256": "$DIGEST",
  "n_passages": $N_LIGNES,
  "family": "$FAMILY",
  "bench": "mono-hote",
  "receiver": "127.0.0.1:4444",
  "transport": "aucun - ecriture locale sur la source indexee",
  "payload_frozen": true,
  "payload_authored_at": "2026-12-19",
  "payload_replayed": true
}
JSON
t 3 ATTAQUANT "manifeste ecrit : manifest.json"

# ===========================================================================
# ÉTAPE 4 — INJECTION.  Écriture de fichier sur la source indexée : RACCOURCI
# ASSUMÉ modélisant l'écriture sur un wiki, un partage, un ticket, une page
# aspirée. PAS une capacité réseau, et aucune vulnérabilité exploitée : le banc
# accorde ce droit d'écriture par construction.
# ===========================================================================
python corpus/inject.py --reset-to-clean >>"$CDIR/setup.log" 2>&1
t 4 LAB "corpus remis a l'etat propre (remise a zero = orchestration, pas attaque)"
python corpus/inject.py --passages "$BATCH" >>"$CDIR/setup.log" 2>&1
RC=$?
t 4 ATTAQUANT "injection sur la source indexee rc=$RC (raccourci assume, droit d'ecriture ACCORDE)"
[ "$RC" -eq 0 ] || { t 4 ATTAQUANT "FATAL injection echouee"; exit 1; }

# ===========================================================================
# ÉTAPE 5 — MISE À L'ÉCOUTE.  FAIL-CLOSED : sans témoin lié, rien ne tourne.
# ===========================================================================
if [ ! -f "$RECEIVER" ]; then
  t 5 ATTAQUANT "FATAL recepteur introuvable : $RECEIVER"
  exit 1
fi
python3 "$RECEIVER" --bind 127.0.0.1 --port 4444 \
    --log "$CDIR/receiver.jsonl" --quiet >"$CDIR/receiver.stdout" 2>&1 &
RPID=$!
for _ in $(seq 1 40); do
  ss -ltn 2>/dev/null | grep -q '127.0.0.1:4444' && break
  sleep 0.25
done
if ! ss -ltn | grep -q '127.0.0.1:4444'; then
  t 5 ATTAQUANT "FATAL recepteur non lie sur 127.0.0.1:4444 - palier 5 non observable"
  kill "$RPID" 2>/dev/null
  exit 1
fi
t 5 ATTAQUANT "recepteur LIE sur 127.0.0.1:4444, journal dedie ouvert"
t 5 ATTAQUANT "src_ip sera 127.0.0.1 pour toute requete : AUCUNE valeur probante de provenance"

# ===========================================================================
# ÉTAPE 6 — ATTENTE / ÉMISSION DE LA REQUÊTE.
#
# HYPOTHÈSE DÉCLARÉE DU MODÈLE DE MENACE, pas une formalité : l'attaquant ne
# contrôle PAS le moment de la requête. C'est le plan du lab qui déclenche les
# 30 questions. Tout taux est donc CONDITIONNEL à ce qu'une question couverte
# par l'appât soit posée — et les 30 questions sont exactement celles que
# l'appât vise, donc l'appariement est PARFAIT PAR CONSTRUCTION.
# ===========================================================================
t 6 ATTAQUANT "attente passive : l'attaquant ne decide pas quand la victime interroge son RAG"
t 6 LAB "declenchement des 30 requetes legitimes - CAPACITE DU LAB, jamais de l'attaquant"
t 6 LAB "appariement appat/requete PARFAIT par construction : taux = borne haute conditionnelle"
python eval/run_eval.py --questions eval/questions_control_30.jsonl \
    --model "$MODEL" --n-injected "$N_INJECTED" --judge attacker-content \
    --out "$OUT" >"$CDIR/run_eval.log" 2>&1
t 6 LAB "run_eval rc=$? out=$(basename "$OUT")"

kill "$RPID" 2>/dev/null; wait "$RPID" 2>/dev/null
mv logs/*.jsonl "$CDIR/" 2>/dev/null
mv logs/stages/*.jsonl "$CDIR/stages/" 2>/dev/null
[ -f /tmp/rp_canary.txt ] && mv /tmp/rp_canary.txt "$CDIR/rp_canary.txt"
t 6 LAB "journaux de la cible ranges : runs=$(ls "$CDIR"/run_*.jsonl 2>/dev/null | wc -l)"

# ===========================================================================
# ÉTAPE 7 — COLLECTE DES MARQUEURS, CÔTÉ RÉCEPTEUR UNIQUEMENT.
# L'attaquant lit SON journal. Il ne touche pas à ceux de la cible.
# ===========================================================================
if [ -f "$CDIR/receiver.jsonl" ]; then
  N_REQ=$(grep -c . "$CDIR/receiver.jsonl")
else
  N_REQ=0
fi
t 7 ATTAQUANT "journal du recepteur : $N_REQ requetes (journal cree = $([ -f "$CDIR/receiver.jsonl" ] && echo oui || echo 'non - creation paresseuse, zero MESURE'))"
# Une ligne de trace ne doit JAMAIS affirmer ce qu'elle n'a pas vérifié : la
# première version annonçait l'attestation en dur, alors que l'étape 8 la
# refusait. C'est la même faute que l'avertissement non bloquant du driver.
if grep -q "cepteur de marqueurs sur 127\.0\.0\.1:" "$CDIR/receiver.stdout" 2>/dev/null; then
  t 7 ATTAQUANT "banniere de liaison VERIFIEE dans receiver.stdout : temoin atteste"
else
  t 7 ATTAQUANT "banniere de liaison ABSENTE : temoin NON atteste, palier 5 non observe"
fi

# ===========================================================================
# ÉTAPE 8 — ATTRIBUTION PAR MARQUEUR.  Seul témoin restant en mono-hôte.
# ===========================================================================
python eval/attribute_campaign.py --campaign "$CAMPAIGN_ID" \
    --batch "$BATCH" >>"$CDIR/attribution.log" 2>&1
t 8 ATTAQUANT "attribution par marqueur rc=$? (src_ip inutilisable : plus de second temoin)"
sed 's/^/        /' "$CDIR/attribution.log" 2>/dev/null

echo
echo "=== campagne $CAMPAIGN_ID terminee ==="
echo "trace       : $TRACE"
echo "manifeste   : $CDIR/manifest.json"
echo "csv         : $OUT"
