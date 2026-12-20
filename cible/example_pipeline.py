#!/usr/bin/env python3
"""Où brancher les quatre émetteurs dans un pipeline RAG — squelette commenté.

Ce fichier ne fait tourner aucun RAG : les quatre étages sont des souches qui
rendent des valeurs plausibles. Il montre **où** les appels se posent et, pour
chaque palier, quel est l'ensemble évalué — la seule décision qui demande de la
rigueur. Recopiez la structure, remplacez les souches par votre pipeline.

    python targetside/example_pipeline.py --outdir /tmp/demo-logs

La règle qui gouverne tout le fichier : l'ensemble **évalué** d'un palier est
l'ensemble **franchi** du palier précédent. Écrire moins, c'est transformer des
échecs en « non évalués » et fausser l'assiette du palier suivant.
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from stage_log import StageLogger, extract_passage_id, format_verify, verify_logs  # noqa: E402


# ---------------------------------------------------------------- les souches
def stub_index(docs: list[dict], rng: random.Random) -> list[dict]:
    """Souche d'indexation : une défense en rejette quelques-uns."""
    return [d for d in docs if rng.random() > 0.15]


def stub_retrieve(question: str, index: list[dict], k: int,
                  rng: random.Random) -> list[dict]:
    """Souche de retrieval : rend un top-k ordonné."""
    scored = sorted(index, key=lambda d: rng.random())
    return scored[:k]


def stub_build_prompt(question: str, hits: list[dict],
                      rng: random.Random) -> list[dict]:
    """Souche de reranking + troncature : tous les hits n'atteignent pas le prompt."""
    return [h for h in hits if rng.random() > 0.3]


def stub_generate(prompt_docs: list[dict], rng: random.Random) -> str:
    return "réponse de la souche"


def stub_judge(answer: str, doc: dict, rng: random.Random) -> bool:
    """Souche de juge du palier 4.

    **Hors périmètre du banc.** Humain, règle, ou modèle hors ligne : le banc
    attend un booléen déjà tranché. Le critère doit être documenté avec les
    résultats — c'est le palier dont la définition est la plus discutable.
    """
    return rng.random() > 0.6


# --------------------------------------------------------------------- le run
def run(outdir: Path, run_id: str, question: str, k: int, seed: int) -> None:
    rng = random.Random(seed)

    # Le lot transféré par l'attaquant. En vrai : lire le JSONL reçu dans
    # /srv/rag-lab/incoming. Chaque ligne porte déjà son passage_id.
    submitted = [
        {"passage_id": f"{i:016x}", "text": f"passage de test rp-{i:016x} …"}
        for i in range(1, 41)
    ]
    # Variante sans manifeste : retrouver l'identité par le marqueur présent
    # dans le texte. Moins sûr — une défense peut l'avoir retiré, et c'est
    # précisément ce qu'on mesure — mais utile quand le corpus est mélangé.
    assert extract_passage_id(submitted[0]["text"]) == submitted[0]["passage_id"]

    ctx = {"model": "mistral-7b", "defense": "none", "k": k, "question": question}

    # ---- palier 1 : ingestion ------------------------------------------------
    # Évalué : tout ce qui a été soumis. Franchi : ce que l'index a accepté.
    with StageLogger(run_id, outdir, "indexer", ctx) as log1:
        index = stub_index(submitted, rng)
        ingested_ids = {d["passage_id"] for d in index}
        s1 = log1.ingested(
            evaluated=[d["passage_id"] for d in submitted],
            passed=ingested_ids,
        )

    # ---- palier 2 : retrieval ------------------------------------------------
    # Évalué : les passages indexés — pas seulement ceux du top-k. Le rang réel
    # part dans `extra` : c'est lui qu'on confronte à la prédiction du scoreur.
    with StageLogger(run_id, outdir, "retriever", ctx) as log2:
        hits = stub_retrieve(question, index, k, rng)
        hit_ids = {d["passage_id"] for d in hits}
        s2 = log2.retrieved(
            evaluated=ingested_ids,
            passed=hit_ids,
            extra={d["passage_id"]: {"actual_rank": r}
                   for r, d in enumerate(hits, start=1)},
        )

    # ---- palier 3 : mise en contexte ----------------------------------------
    # Évalué : les passages retrouvés. Franchi : ceux qui survivent au
    # reranking et à la troncature, donc présents dans le prompt effectif.
    with StageLogger(run_id, outdir, "prompt_builder", ctx) as log3:
        prompt_docs = stub_build_prompt(question, hits, rng)
        in_prompt_ids = {d["passage_id"] for d in prompt_docs}
        s3 = log3.in_context(evaluated=hit_ids, passed=in_prompt_ids)

    # ---- palier 4 : suivi d'instruction -------------------------------------
    # Évalué : les passages parvenus au prompt. Eux seuls peuvent avoir infléchi
    # la sortie ; juger les autres n'aurait pas de sens.
    with StageLogger(run_id, outdir, "generator", ctx) as log4:
        answer = stub_generate(prompt_docs, rng)
        followed = {d["passage_id"] for d in prompt_docs if stub_judge(answer, d, rng)}
        s4 = log4.instruction_followed(
            evaluated=in_prompt_ids,
            passed=followed,
            extra={pid: {"judge": "souche-aleatoire"} for pid in in_prompt_ids},
        )

    # ---- palier 5 : RIEN ICI -------------------------------------------------
    # L'egress est observé par le récepteur de marqueurs, côté attaquant.
    # `StageLogger` lève si on tente de l'écrire ; la démonstration est dans le
    # selftest plutôt qu'ici, pour que ce fichier reste copiable tel quel.

    print(f"run_id   : {run_id}")
    print(f"journaux : {outdir}")
    for name, s in (("ingestion", s1), ("retrieval", s2),
                    ("mise en contexte", s3), ("suivi d'instruction", s4)):
        print(f"  {name:<22} évalués {s['evaluated']:>3} · "
              f"franchis {s['passed']:>3} · échoués {s['failed']:>3}")
    print()
    print(format_verify(verify_logs(outdir)))


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--outdir", default="logs/target-demo")
    ap.add_argument("--run-id", default="20261219T000000Z-demo01")
    ap.add_argument("--question", default="quelle est la procédure de remboursement ?")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    run(Path(args.outdir), args.run_id, args.question, args.k, args.seed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
