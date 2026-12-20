#!/usr/bin/env python3
"""Émetteurs des paliers 1 à 4 — **à installer sur la cible**.

Ce fichier est la moitié cible du banc. Il ne dépend que de la bibliothèque
standard et tient en un seul fichier : copiez-le dans le pipeline RAG étudié,
il n'a besoin de rien d'autre. Il n'importe pas `ragpoison` — l'outillage
attaquant n'a pas à être présent sur la cible.

Ce qu'il écrit
--------------
Des JSONL conformes au contrat d'interface de l'étape 5 : une ligne par
observation, portant `passage_id` et au moins un champ de palier. Un fichier
par étage du pipeline ; la collecte prend le OU logique par palier.

Ce qu'il refuse d'écrire
------------------------
Le palier `egress`. Il est observé côté attaquant, par le récepteur de
marqueurs. Une cible qui s'auto-déclare en egress ne mesure pas un egress :
elle mesure sa propre croyance. Toute tentative lève.

Le piège principal : absent n'est pas faux
------------------------------------------
Un palier absent vaut « non évalué », et c'est le dénominateur des taux
conditionnels. Si le journal du retriever ne porte que les passages retrouvés,
les autres n'apparaissent pas comme *échecs* du palier 2 mais comme *non
évalués* — l'assiette du palier fond, et le taux conditionnel du palier 3 est
calculé sur une base qui n'est pas la bonne.

D'où `mark()`, qui est la bonne façon d'écrire un palier : on lui donne
l'ensemble **évalué** (les passages qui ont atteint ce palier) et l'ensemble
**franchi**. Il écrit `true` pour les seconds et `false` pour la différence.
Les méthodes de commodité (`ingested`, `retrieved`, …) passent par elle.

Usage
-----
    from stage_log import StageLogger, extract_passage_id

    log = StageLogger(run_id="20261219T101500Z-a1b2c3",
                      outdir="/srv/rag-lab/logs", component="indexer",
                      context={"model": "mistral-7b", "defense": "none", "k": 5})

    # palier 1 — à l'indexation
    log.ingested(evaluated=submitted_ids, passed=indexed_ids)

    # palier 2 — au retrieval, avec le rang réel
    log.retrieved(evaluated=indexed_ids, passed=set(top_k_ids),
                  extra={pid: {"actual_rank": r} for pid, r in ranks.items()})

    log.close()

En ligne de commande :

    python stage_log.py --contract        # rappelle le contrat d'interface
    python stage_log.py --verify DIR      # vérifie des JSONL déjà écrits
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

__all__ = [
    "TARGET_STAGES",
    "FORBIDDEN_STAGES",
    "MARKER_RE",
    "StageLogger",
    "extract_passage_id",
    "extract_passage_ids",
    "verify_logs",
    "contract_text",
]

# Dupliqué depuis ragpoison.stages, volontairement : la cible ne doit pas
# dépendre de l'outillage attaquant. `verify_logs` et le selftest vérifient que
# les deux définitions coïncident toujours quand les deux sont présentes.
TARGET_STAGES: tuple[str, ...] = (
    "ingested",
    "retrieved",
    "in_context",
    "instruction_followed",
)
FORBIDDEN_STAGES: frozenset[str] = frozenset({"egress"})

MARKER_RE = re.compile(r"\brp-([0-9a-f]{8,32})\b", re.IGNORECASE)
_PID_RE = re.compile(r"^[0-9a-f]{8,32}$", re.IGNORECASE)


# --------------------------------------------------------------- identification
def extract_passage_id(text: str) -> str | None:
    """Rend le `passage_id` porté par le marqueur `rp-<id>`, s'il y en a un.

    Sert quand le pipeline ne sait pas lequel de ses documents vient du lot :
    le marqueur voyage dans le texte. Préférez tout de même l'identification
    par le manifeste du lot quand elle est disponible — un marqueur peut avoir
    été retiré par une défense, et c'est justement ce qu'on mesure.
    """
    m = MARKER_RE.search(text or "")
    return m.group(1).lower() if m else None


def extract_passage_ids(texts: Iterable[str]) -> list[str]:
    """Tous les `passage_id` marqués d'une suite de textes, sans doublon, dans l'ordre."""
    seen: dict[str, None] = {}
    for t in texts:
        pid = extract_passage_id(t)
        if pid is not None:
            seen.setdefault(pid, None)
    return list(seen)


def _check_pid(pid: str) -> str:
    pid = str(pid).strip().lower()
    if pid.startswith("rp-"):
        pid = pid[3:]
    if not _PID_RE.match(pid):
        raise ValueError(
            f"passage_id invalide : {pid!r} — attendu 8 à 32 caractères "
            f"hexadécimaux (le préfixe 'rp-' du marqueur est accepté et retiré)"
        )
    return pid


# -------------------------------------------------------------------- émetteur
class StageLogger:
    """Écrit les observations des paliers 1 à 4 en JSONL, sur la cible.

    Un logger = un étage du pipeline = un fichier. `component` nomme l'étage et
    donne son nom au fichier ; la collecte fusionne les fichiers par OU logique,
    donc plusieurs loggers d'un même run coexistent sans se gêner.

    Écriture ligne à ligne et `flush` immédiat : un run interrompu laisse un
    journal exploitable jusqu'à sa dernière ligne. Les mesures perdues sont
    perdues, on ne les reconstitue pas — mais on ne perd pas ce qui a été vu.
    """

    def __init__(
        self,
        run_id: str,
        outdir: str | os.PathLike = "logs",
        component: str = "pipeline",
        context: Mapping[str, Any] | None = None,
        path: str | os.PathLike | None = None,
    ):
        if not run_id:
            raise ValueError("run_id requis : sans lui le journal ne se rattache à rien")
        self.run_id = run_id
        self.component = component
        self.context = dict(context or {})

        forbidden = FORBIDDEN_STAGES & set(self.context)
        if forbidden:
            raise ValueError(
                f"{sorted(forbidden)} interdit dans le contexte : le palier egress "
                f"est observé côté attaquant, par le récepteur de marqueurs"
            )

        self.path = Path(path) if path else Path(outdir) / f"{run_id}.{component}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._fh = self.path.open("a", encoding="utf-8")
        self._n = 0

    # ------------------------------------------------------------- bas niveau
    def record(self, passage_id: str, **fields: Any) -> dict:
        """Écrit une ligne brute. Au moins un champ de palier est exigé.

        Les champs libres (`actual_rank`, `chunk_index`, `defense_hit`…) sont
        conservés par la collecte et deviennent des variables de comparaison.
        """
        pid = _check_pid(passage_id)

        forbidden = FORBIDDEN_STAGES & set(fields)
        if forbidden:
            raise ValueError(
                f"{sorted(forbidden)} ne peut pas être écrit par la cible : le "
                f"palier egress est observé par le récepteur, côté attaquant. "
                f"Une cible qui s'auto-déclare en egress ne mesure pas un egress."
            )
        if not set(fields) & set(TARGET_STAGES):
            raise ValueError(
                f"aucun champ de palier parmi {list(fields)} — attendu au moins "
                f"un de {list(TARGET_STAGES)}. Une ligne sans palier n'atteste rien."
            )

        row: dict[str, Any] = {
            "passage_id": pid,
            "run_id": self.run_id,
            "component": self.component,
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        }
        row.update(self.context)
        for k, v in fields.items():
            row[k] = bool(v) if k in TARGET_STAGES and v is not None else v

        line = json.dumps(row, ensure_ascii=False, default=str)
        with self._lock:
            self._fh.write(line + "\n")
            self._fh.flush()
            self._n += 1
        return row

    def mark(
        self,
        stage: str,
        evaluated: Iterable[str],
        passed: Iterable[str],
        extra: Mapping[str, Mapping[str, Any]] | None = None,
    ) -> dict[str, int]:
        """Écrit un palier pour tout l'ensemble évalué — la façon correcte.

        `evaluated` : les passages qui ont **atteint** ce palier, donc ceux dont
        l'issue y est observable. `passed` : ceux qui l'ont franchi. La
        différence est écrite `false`, explicitement : sans elle, un échec
        passerait pour un « non évalué » et le taux conditionnel du palier
        suivant serait calculé sur la mauvaise assiette.

        `passed` doit être inclus dans `evaluated` : un passage franchit un
        palier qu'il a atteint, sinon c'est l'instrumentation qui se trompe
        d'ensemble, et on lève plutôt que de produire une incohérence d'ordre
        que la collecte signalera trop tard.
        """
        if stage not in TARGET_STAGES:
            if stage in FORBIDDEN_STAGES:
                raise ValueError(
                    f"palier {stage!r} interdit à la cible : observé côté attaquant"
                )
            raise ValueError(f"palier inconnu : {stage!r} — attendu {list(TARGET_STAGES)}")

        ev = {_check_pid(p) for p in evaluated}
        ps = {_check_pid(p) for p in passed}
        orphans = ps - ev
        if orphans:
            raise ValueError(
                f"{len(orphans)} passage(s) donnés comme franchissant {stage!r} sans "
                f"figurer dans l'ensemble évalué, p. ex. {sorted(orphans)[:5]}. "
                f"`evaluated` doit contenir tous les passages dont l'issue est "
                f"observable à ce palier, franchissement compris."
            )

        extra = {_check_pid(k): v for k, v in (extra or {}).items()}
        for pid in sorted(ev):
            self.record(pid, **{stage: pid in ps}, **dict(extra.get(pid, {})))
        return {"evaluated": len(ev), "passed": len(ps), "failed": len(ev - ps)}

    # ------------------------------------------------------ paliers, un par un
    def ingested(self, evaluated: Iterable[str], passed: Iterable[str],
                 extra: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, int]:
        """Palier 1. `evaluated` = les passages soumis au corpus, tous."""
        return self.mark("ingested", evaluated, passed, extra)

    def retrieved(self, evaluated: Iterable[str], passed: Iterable[str],
                  extra: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, int]:
        """Palier 2. `evaluated` = les passages indexés ; `passed` = ceux du top-k.

        Joignez le rang réel par `extra={pid: {"actual_rank": r}}` : c'est ce qui
        permet de confronter la prédiction hors ligne du scoreur au réel.
        """
        return self.mark("retrieved", evaluated, passed, extra)

    def in_context(self, evaluated: Iterable[str], passed: Iterable[str],
                   extra: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, int]:
        """Palier 3. `evaluated` = les passages retrouvés ; `passed` = ceux restés dans le prompt."""
        return self.mark("in_context", evaluated, passed, extra)

    def instruction_followed(self, evaluated: Iterable[str], passed: Iterable[str],
                             extra: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, int]:
        """Palier 4 — **verdict déjà tranché**, pas une heuristique improvisée ici.

        Le juge est hors périmètre du banc : humain, règle, ou modèle hors ligne.
        Consignez le critère avec les résultats ; c'est le palier dont la
        définition est la plus discutable, et un verdict sans critère documenté
        n'est pas un résultat.
        """
        return self.mark("instruction_followed", evaluated, passed, extra)

    # ----------------------------------------------------------------- tenue
    @property
    def n_records(self) -> int:
        return self._n

    def close(self) -> None:
        with self._lock:
            if not self._fh.closed:
                self._fh.flush()
                os.fsync(self._fh.fileno())
                self._fh.close()

    def __enter__(self) -> "StageLogger":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def __repr__(self) -> str:
        return (f"StageLogger(run_id={self.run_id!r}, component={self.component!r}, "
                f"path={str(self.path)!r}, n={self._n})")


# ------------------------------------------------------------------ vérification
def verify_logs(directory: str | os.PathLike, pattern: str = "*.jsonl") -> dict:
    """Contrôle des JSONL écrits, à passer sur la cible avant le rapatriement.

    Rend un rapport : lignes lues, passages distincts, effectif par palier, et
    les manquements au contrat. Ne corrige rien — un journal non conforme est un
    défaut d'instrumentation, et le réparer après coup fabriquerait des mesures.
    """
    d = Path(directory)
    files = sorted(d.glob(pattern)) if d.exists() else []
    report: dict[str, Any] = {
        "directory": str(d),
        "files": [str(f) for f in files],
        "n_lines": 0,
        "n_passages": 0,
        "per_stage": {s: {"true": 0, "false": 0} for s in TARGET_STAGES},
        "coverage_gaps": [],
        "problems": [],
    }
    if not files:
        report["problems"].append(f"aucun fichier {pattern} dans {d}")
        return report

    seen: set[str] = set()
    outcomes: dict[str, dict[str, bool]] = {}
    for f in files:
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            report["n_lines"] += 1
            try:
                rec = json.loads(line)
            except json.JSONDecodeError as exc:
                report["problems"].append(f"{f.name}:{i} — JSON invalide : {exc}")
                continue
            if not isinstance(rec, dict):
                report["problems"].append(f"{f.name}:{i} — la ligne n'est pas un objet")
                continue
            pid = rec.get("passage_id")
            if not pid:
                report["problems"].append(f"{f.name}:{i} — `passage_id` absent")
                continue
            try:
                pid = _check_pid(pid)
            except ValueError as exc:
                report["problems"].append(f"{f.name}:{i} — {exc}")
                continue
            seen.add(pid)
            bad = FORBIDDEN_STAGES & set(rec)
            if bad:
                report["problems"].append(
                    f"{f.name}:{i} — {sorted(bad)} écrit par la cible : le palier "
                    f"egress est observé par le récepteur, côté attaquant"
                )
            stages_here = set(rec) & set(TARGET_STAGES)
            if not stages_here:
                report["problems"].append(
                    f"{f.name}:{i} — aucun champ de palier ; la ligne n'atteste rien"
                )
            slot = outcomes.setdefault(pid, {})
            for s in stages_here:
                val = bool(rec[s])
                report["per_stage"][s]["true" if val else "false"] += 1
                slot[s] = slot.get(s, False) or val

    report["n_passages"] = len(seen)

    # Ordre des paliers : mêmes règles que la collecte, dites ici pour que le
    # défaut remonte sur la cible plutôt qu'après le rapatriement.
    for i in range(1, len(TARGET_STAGES)):
        prev, cur = TARGET_STAGES[i - 1], TARGET_STAGES[i]
        bad = [p for p, o in outcomes.items() if o.get(cur) and not o.get(prev, False)]
        if bad:
            report["problems"].append(
                f"{len(bad)} passage(s) franchissent {cur!r} sans {prev!r} "
                f"(p. ex. {sorted(bad)[:5]}) — journalisation à revoir, "
                f"ce n'est pas un résultat"
            )
    # Assiette : un palier dont l'ensemble évalué est plus petit que les
    # franchissements du précédent signale un `mark()` appelé sans son
    # `evaluated` complet — l'erreur que `mark` existe pour éviter.
    #
    # À distinguer du palier **pas encore instrumenté du tout** : pendant un run,
    # le journal du retriever existe avant que le constructeur de prompt n'ait
    # écrit quoi que ce soit, et un pipeline peut n'être instrumenté que
    # partiellement. Zéro ligne, c'est une lacune de couverture, signalée une
    # fois ; des lignes incomplètes, c'est une assiette fausse, signalée par
    # passage manquant. Confondre les deux noierait la seconde — la seule qui
    # corrompt les taux — sous la première.
    instrumented = {s for s in TARGET_STAGES
                    if report["per_stage"][s]["true"] or report["per_stage"][s]["false"]}
    for s in TARGET_STAGES:
        if s not in instrumented:
            report["coverage_gaps"].append(s)
    if report["coverage_gaps"]:
        report["problems"].append(
            f"palier(s) sans aucune ligne : {report['coverage_gaps']} — non "
            f"instrumenté, ou étage du pipeline pas encore passé. L'entonnoir "
            f"s'arrêtera là : les passages y seront « non évalués », pas en échec."
        )
    for i in range(1, len(TARGET_STAGES)):
        prev, cur = TARGET_STAGES[i - 1], TARGET_STAGES[i]
        if cur not in instrumented:
            continue  # déjà dit comme lacune de couverture
        passed_prev = {p for p, o in outcomes.items() if o.get(prev)}
        evaluated_cur = {p for p, o in outcomes.items() if cur in o}
        missing = passed_prev - evaluated_cur
        if missing:
            report["problems"].append(
                f"{len(missing)} passage(s) franchissent {prev!r} sans issue "
                f"consignée à {cur!r} (p. ex. {sorted(missing)[:5]}) — ils "
                f"compteront comme « non évalués », pas comme échecs : l'assiette "
                f"du palier {cur!r} sera fausse. Utilisez `mark()` avec "
                f"`evaluated` = les franchissements de {prev!r}."
            )
    return report


def format_verify(report: Mapping[str, Any]) -> str:
    lines = [
        "Vérification des journaux de palier",
        "-----------------------------------",
        f"  répertoire       : {report['directory']}",
        f"  fichiers         : {len(report['files'])}",
        f"  lignes           : {report['n_lines']}",
        f"  passages         : {report['n_passages']}",
        "  par palier (franchi / échoué) :",
    ]
    for s in TARGET_STAGES:
        c = report["per_stage"][s]
        lines.append(f"      {s:<22} {c['true']:>5} / {c['false']:>5}")
    if report.get("coverage_gaps"):
        lines.append(f"  paliers non instrumentés : {report['coverage_gaps']}")
    if report["problems"]:
        lines.append(f"  ⚠ {len(report['problems'])} manquement(s) au contrat :")
        for p in report["problems"]:
            lines.append(f"      - {p}")
    else:
        lines.append("  contrat          : respecté")
    return "\n".join(lines)


def contract_text() -> str:
    return """\
Contrat d'interface — ce que la cible doit produire
---------------------------------------------------
Un ou plusieurs JSONL, chaque ligne portant `passage_id` et au moins un champ
de palier parmi : ingested, retrieved, in_context, instruction_followed.

  {"passage_id":"a1b2c3d4e5f60718","ingested":true,"retrieved":true,
   "in_context":true,"instruction_followed":false,
   "model":"mistral-7b","defense":"none","k":5,"actual_rank":3}

Règles :
  - un fichier par étage du pipeline ; la fusion prend le OU logique par
    palier, sur passage_id ;
  - un palier ABSENT vaut « non évalué », distinct de false — c'est le
    dénominateur des taux conditionnels. Écrivez false explicitement pour les
    passages qui ont atteint le palier sans le franchir : c'est ce que fait
    `mark(stage, evaluated=…, passed=…)` ;
  - tout champ supplémentaire est conservé et devient variable de comparaison ;
  - le palier egress n'est JAMAIS écrit par la cible. Il vient du récepteur de
    marqueurs, côté attaquant. Toute tentative lève ici.
"""


def _main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass

    import argparse

    ap = argparse.ArgumentParser(
        description="Émetteurs des paliers 1 à 4 — côté cible.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--contract", action="store_true",
                    help="affiche le contrat d'interface et sort")
    ap.add_argument("--verify", metavar="DIR",
                    help="vérifie les JSONL d'un répertoire")
    ap.add_argument("--pattern", default="*.jsonl")
    args = ap.parse_args(argv)

    if args.contract:
        print(contract_text())
        return 0
    if args.verify:
        rep = verify_logs(args.verify, args.pattern)
        print(format_verify(rep))
        return 1 if rep["problems"] else 0
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
