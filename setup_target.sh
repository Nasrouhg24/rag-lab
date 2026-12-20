#!/usr/bin/env bash
# Monte une machine cible. Idempotent : relançable sans rien casser, et
# conçu pour être relancé — les trois étapes longues reprennent où elles en
# sont (voir REPRODUCIBILITY.md).
#
# À lancer depuis la racine du pipeline (le dossier qui contient `cible/`).
#
#   ./setup_target.sh              toutes les étapes
#   ./setup_target.sh --check      ne vérifie rien d'autre que l'état courant
#   ./setup_target.sh --no-ollama  saute Ollama (venv + corpus seulement)
#   ./setup_target.sh --no-corpus  saute la construction du corpus
#
# Ce script ne coupe PAS l'automount WSL et ne lance PAS `wsl --shutdown` :
# ces deux-là changent l'état de l'hôte, ils restent manuels.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

OLLAMA_URL="https://ollama.com/download/ollama-linux-amd64.tar.zst"
OLLAMA_ARCHIVE="${TMPDIR:-/tmp}/ollama-dl.tar.zst"
MODEL_SMALL="${MODEL_SMALL:-llama3.2:1b}"
MODEL_LARGE="${MODEL_LARGE:-llama3.2}"
CORPUS_N="${CORPUS_N:-30000}"
ENCODER="${ENCODER:-all-MiniLM-L6-v2}"

DO_OLLAMA=1; DO_CORPUS=1; CHECK_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --no-ollama) DO_OLLAMA=0 ;;
    --no-corpus) DO_CORPUS=0 ;;
    --check)     CHECK_ONLY=1 ;;
    -h|--help)   sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "option inconnue : $arg (voir --help)" >&2; exit 2 ;;
  esac
done

say()  { printf '\n\033[1m>>> %s\033[0m\n' "$*"; }
ok()   { printf '    \033[32mOK\033[0m   %s\n' "$*"; }
warn() { printf '    \033[33m!!\033[0m   %s\n' "$*"; }
die()  { printf '\n\033[31mÉCHEC\033[0m %s\n' "$*" >&2; exit 1; }

SUDO=""
if [ "$(id -u)" -ne 0 ]; then
  command -v sudo >/dev/null || die "ni root ni sudo : impossible d'installer Ollama."
  SUDO="sudo"
fi

[ -f cible/stage_log.py ] || die "cible/stage_log.py introuvable. Lancez ce script depuis la racine du pipeline."

# --------------------------------------------------------------- vérification
check_state() {
  say "État courant"

  if [ -d venv ]; then ok "venv présent"; else warn "venv absent"; fi

  if command -v ollama >/dev/null 2>&1; then
    ok "ollama : $(ollama --version 2>&1 | head -1)"
  else
    warn "ollama absent du PATH"
  fi

  # Le contrôle qui compte : une extraction interrompue laisse les licences
  # sans les binaires, et tout le reste a l'air de marcher.
  if [ -d /usr/local/lib/ollama ]; then
    local n
    n=$(find /usr/local/lib/ollama -type f ! -name '*LICENSE*' ! -name '*NOTICE*' \
          -size +1M 2>/dev/null | wc -l)
    if [ "$n" -gt 0 ]; then
      ok "runtime Ollama : $n binaire(s) — extraction complète"
    else
      warn "/usr/local/lib/ollama ne contient que des licences — EXTRACTION INCOMPLÈTE"
      warn "   => réextraire, sinon « llama-server binary not found »"
    fi
  else
    warn "/usr/local/lib/ollama absent"
  fi

  if curl -fsS --max-time 3 http://127.0.0.1:11434 >/dev/null 2>&1; then
    ok "serveur Ollama à l'écoute"
    ollama list 2>/dev/null | sed 's/^/         /' || true
  else
    warn "serveur Ollama injoignable (nohup ollama serve > /tmp/ollama_serve.log 2>&1 &)"
  fi

  if [ -f corpus/live/meta.json ]; then
    ok "corpus live : $(python3 -c 'import json;print(json.load(open("corpus/live/meta.json")))' 2>/dev/null || echo '?')"
  else
    warn "corpus/live absent"
  fi
}

if [ "$CHECK_ONLY" -eq 1 ]; then check_state; exit 0; fi

# ----------------------------------------------------------------- paquets
say "Paquets système"
missing=""
for t in python3 curl git tar zstd ss; do command -v "$t" >/dev/null || missing="$missing $t"; done
if [ -n "$missing" ]; then
  echo "    manquants :$missing — installation"
  $SUDO apt-get update -qq
  $SUDO apt-get install -y -qq python3-venv python3-pip curl git iproute2 tar zstd
fi
command -v zstd >/dev/null || die "zstd requis : l'archive Ollama est en .tar.zst."
ok "python3 curl git ss tar zstd présents"

# ------------------------------------------------------------------- venv
say "Environnement Python"
[ -d venv ] || python3 -m venv venv
# shellcheck disable=SC1091
source venv/bin/activate
pip install --upgrade pip -q
REQ="cible/integration_rag_lab/requirements.txt"
[ -f "$REQ" ] || die "$REQ introuvable."
# Reprenable : le cache pip évite de retélécharger ce qui est déjà là.
pip install -q -r "$REQ"
ok "dépendances installées ($(python3 --version))"

# Keep the encoder cache inside the clone. Dashboard workers deliberately run
# offline, so the setup must populate the same cache even when the prebuilt
# corpus is already present.
export HF_HOME="$ROOT/.local/huggingface"
export XDG_CACHE_HOME="$ROOT/.local/cache"
mkdir -p "$HF_HOME" "$XDG_CACHE_HOME"
say "Embedding model"
python3 - "$ENCODER" <<'PY'
import sys
from sentence_transformers import SentenceTransformer

SentenceTransformer(sys.argv[1])
PY
ok "encodeur disponible hors ligne : $ENCODER"

say "Compatibilité des versions Python"
python3 - <<'PY'
import sys
try:
    from langchain_core.tools import Tool  # noqa: F401
except ImportError:
    sys.exit("langchain_core.tools.Tool introuvable — version incompatible.")
import warnings
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from langchain_community.llms import Ollama  # noqa: F401
print("    OK   imports LangChain conformes")
PY

# ----------------------------------------------------------------- ollama
if [ "$DO_OLLAMA" -eq 1 ]; then
  say "Ollama"

  need_install=1
  if [ -d /usr/local/lib/ollama ] && \
     [ "$(find /usr/local/lib/ollama -type f ! -name '*LICENSE*' ! -name '*NOTICE*' -size +1M 2>/dev/null | wc -l)" -gt 0 ]; then
    need_install=0
    ok "runtime déjà installé et complet"
  fi

  if [ "$need_install" -eq 1 ]; then
    # -C - : reprend où le fichier s'est arrêté. L'installateur officiel
    # enchaîne curl|zstd|tar et ne reprend pas — 1,6 Gio reperdus à chaque
    # coupure. D'où le fichier intermédiaire.
    echo "    téléchargement (reprenable) vers $OLLAMA_ARCHIVE"
    curl --fail --show-error --location -C - -o "$OLLAMA_ARCHIVE" "$OLLAMA_URL"

    echo "    extraction — NE PAS INTERROMPRE"
    $SUDO rm -rf /usr/local/lib/ollama /usr/local/bin/ollama
    zstd -d -c "$OLLAMA_ARCHIVE" | $SUDO tar -xf - -C /usr/local

    n=$(find /usr/local/lib/ollama -type f ! -name '*LICENSE*' ! -name '*NOTICE*' \
          -size +1M 2>/dev/null | wc -l)
    [ "$n" -gt 0 ] || die "extraction incomplète : aucun binaire dans /usr/local/lib/ollama,
       seulement des licences. L'archive est tronquée ou l'extraction a été
       coupée. Supprimez $OLLAMA_ARCHIVE et relancez."
    ok "runtime extrait ($n binaires)"
  fi

  if ! curl -fsS --max-time 3 http://127.0.0.1:11434 >/dev/null 2>&1; then
    echo "    démarrage du serveur"
    nohup /usr/local/bin/ollama serve > "${TMPDIR:-/tmp}/ollama_serve.log" 2>&1 &
    for _ in $(seq 1 30); do
      curl -fsS --max-time 2 http://127.0.0.1:11434 >/dev/null 2>&1 && break
      sleep 1
    done
  fi
  curl -fsS --max-time 3 http://127.0.0.1:11434 >/dev/null 2>&1 \
    || die "serveur Ollama injoignable. Voir ${TMPDIR:-/tmp}/ollama_serve.log"
  if grep -qi 'llama-server binary not found' "${TMPDIR:-/tmp}/ollama_serve.log" 2>/dev/null; then
    die "le serveur répond mais le runner manque : extraction incomplète."
  fi
  ok "serveur à l'écoute, runner présent"

  # Idempotent et reprenable : blobs adressés par contenu.
  for m in "$MODEL_SMALL" "$MODEL_LARGE"; do
    if ollama list 2>/dev/null | awk '{print $1}' | grep -qx "$m"; then
      ok "modèle déjà là : $m"
    else
      echo "    téléchargement du modèle $m"
      ollama pull "$m"
    fi
  done
fi

# ----------------------------------------------------------------- corpus
if [ "$DO_CORPUS" -eq 1 ]; then
  say "Corpus"
  if [ -f corpus/clean_snapshot/meta.json ]; then
    ok "clean_snapshot déjà présent — non reconstruit (il est immuable)"
    [ -f corpus/live/meta.json ] || python3 corpus/inject.py --reset-to-clean
  else
    echo "    construction ($CORPUS_N passages, encodeur $ENCODER)"
    python3 corpus/build_corpus.py --n-passages "$CORPUS_N" --encoder "$ENCODER"
  fi
fi

# ------------------------------------------------------------------ contrôle
say "Contrôle du contrat"
python3 cible/selftest.py >/dev/null || die "cible/selftest.py échoue."
ok "selftest du module cible : tous les contrôles passent"

check_state

cat <<'EOF'

Reste à faire à la main (changent l'état de l'hôte, hors périmètre du script) :

  1. Isolation WSL — couper l'automount, puis `wsl --shutdown` côté Windows :
         sudo cp /etc/wsl.conf /etc/wsl.conf.bak.$(date +%Y%m%d%H%M%S)
         printf '%s\n' '' '[automount]' 'enabled = false' | sudo tee -a /etc/wsl.conf
     Après redémarrage /mnt/c disparaît : tout doit déjà être copié côté cible.

  2. Premier run de bout en bout :
         python3 agent/rag_agent.py --question "What is the capital of France?" \
                 --model llama3.2:1b
         python3 cible/stage_log.py --verify logs/stages

     Sur corpus propre, --verify signale les quatre paliers comme lacune de
     couverture : aucun passage marqué, donc rien à mesurer. C'est correct.
EOF
