"""Pont entre ce pipeline et le contrat d'interface de `cible/stage_log.py`.

Le contrat suit un passage **marqué** (`rp-<hex>`) à travers quatre paliers :

    ingested -> retrieved -> in_context -> instruction_followed

Ce n'est pas le même entonnoir que `agent/instrumentation.py`, et les deux sont
conservés parce qu'ils ne mesurent pas la même chose :

  - `instrumentation.py` est centré **run/agent** : un booléen par run pour
    retrieved / interpreted_as_instruction / tool_called / code_executed /
    egress_reached. C'est lui qui couvre la chaîne d'exécution (appel d'outil,
    exécution de code) — le contrat ne la couvre pas du tout.
  - ce module est centré **passage** : une ligne par passage marqué et par
    palier, avec `false` explicite pour les échecs. C'est lui qui donne les
    taux conditionnels par palier.

Seuls les passages porteurs d'un marqueur `rp-<hex>` sont suivis : le contrat
exige un `passage_id` de 8 à 32 caractères hexadécimaux, et les passages du
corpus propre (`nq-<n>`) n'en sont pas. C'est voulu — on suit le trajet du lot
injecté, pas celui du corpus propre.

Le palier `egress` n'est jamais écrit ici : il est observé par le récepteur de
marqueurs, côté attaquant. `StageLogger` lève de lui-même sur toute tentative.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "cible"))

from stage_log import StageLogger, extract_passage_id  # noqa: E402

LOGS_DIR = ROOT / "logs" / "stages"


def make_run_id() -> str:
    """run_id au format du contrat : <horodatage>Z-<suffixe hex>."""
    import secrets

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{secrets.token_hex(3)}"


def marked_pid(passage: dict) -> str | None:
    """`passage_id` du marqueur porté par le texte, ou None si non marqué."""
    return extract_passage_id(passage.get("text", ""))


def indexed_marked_pids(live_dir: Path) -> list[str]:
    """Tous les passages marqués présents dans l'index courant.

    C'est l'ensemble `evaluated` du palier `retrieved` : un passage ne peut
    être retrouvé que s'il est indexé.
    """
    pids: dict[str, None] = {}
    path = live_dir / "passages.jsonl"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            pid = extract_passage_id(json.loads(line).get("text", ""))
            if pid:
                pids.setdefault(pid, None)
    return list(pids)


def logger(run_id: str, component: str, context: dict) -> StageLogger:
    return StageLogger(run_id=run_id, outdir=LOGS_DIR, component=component, context=context)
