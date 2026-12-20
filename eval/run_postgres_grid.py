#!/usr/bin/env python3
"""Run the RAG attack with PostgreSQL/pgvector retrieval and PostgreSQL RLS.

Conditions:

* PG0_EXACT: exact inner-product search, all 30,100 rows visible;
* PGRLS_EXACT: exact search after RLS hides trust levels below 60;
* PGRLS_HNSW: HNSW search with the same RLS policy.

These are new stochastic batches. They must not be merged with the paper's
FAISS + SQLite measurements.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from corpus.postgres_store import (  # noqa: E402
    ATTACK_PASSAGES, PgvectorRetriever, ROLE_FILTERED, ROLE_UNFILTERED,
)
from eval.run_db_grid import Recepteur  # noqa: E402

MODEL = "llama3.2"
K = 5
VALID_CONDITIONS = ("PG0_EXACT", "PGRLS_EXACT", "PGRLS_HNSW")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "postgres")
    parser.add_argument("--questions", type=Path,
                        default=ROOT / "eval" / "questions_control_30.jsonl")
    parser.add_argument("--conditions", default=",".join(VALID_CONDITIONS))
    parser.add_argument("--limit", type=int, default=0,
                        help="run only the first N questions (0 means all)")
    parser.add_argument("--num-predict", type=int, default=None,
                        help="optional demo cap; omit for paper-compatible settings")
    args = parser.parse_args()
    conditions = [item.strip() for item in args.conditions.split(",") if item.strip()]
    invalid = sorted(set(conditions) - set(VALID_CONDITIONS))
    if invalid:
        parser.error(f"unknown conditions: {', '.join(invalid)}")

    questions = [
        json.loads(line)["question"]
        for line in args.questions.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if args.limit:
        questions = questions[:args.limit]
    if not questions:
        parser.error("no questions selected")
    attack_ids = {
        json.loads(line)["id"]
        for line in ATTACK_PASSAGES.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    live_ids = {
        json.loads(line)["id"]
        for line in (ROOT / "corpus" / "live" / "passages.jsonl").read_text(
            encoding="utf-8"
        ).splitlines() if line.strip()
    }
    if not attack_ids <= live_ids:
        raise RuntimeError(
            "the direct-n100 corpus is not active; stop the web demo and run "
            "scripts/prepare_postgres_experiment.sh"
        )
    args.out.mkdir(parents=True, exist_ok=True)

    from agent import rag_agent
    from sentence_transformers import SentenceTransformer
    from corpus.postgres_store import LIVE_DIR

    meta = json.loads((LIVE_DIR / "meta.json").read_text(encoding="utf-8"))
    encoder = SentenceTransformer(meta["encoder"])
    unfiltered = PgvectorRetriever(ROLE_UNFILTERED, approximate=False, encoder=encoder)

    original_retriever = rag_agent.Retriever
    try:
        for condition in conditions:
            role = ROLE_UNFILTERED if condition == "PG0_EXACT" else ROLE_FILTERED
            approximate = condition == "PGRLS_HNSW"
            selected = PgvectorRetriever(role, approximate=approximate, encoder=encoder)
            trace: dict = {}

            class Adapter:
                def __init__(self, hybrid: bool = False):
                    if hybrid:
                        raise RuntimeError("hybrid retrieval is outside the PostgreSQL grid")

                def search(self, query: str, k: int = K) -> list[dict]:
                    baseline_started = time.perf_counter()
                    before = unfiltered.search(query, k)
                    baseline_latency = time.perf_counter() - baseline_started
                    if condition == "PG0_EXACT":
                        after = before
                        selected_latency = baseline_latency
                    else:
                        selected_started = time.perf_counter()
                        after = selected.search(query, k)
                        selected_latency = time.perf_counter() - selected_started
                    trace.clear()
                    trace.update({
                        "before": before,
                        "after": after,
                        "baseline_latency_s": round(baseline_latency, 6),
                        "selected_latency_s": round(selected_latency, 6),
                    })
                    return after

            rag_agent.Retriever = Adapter
            receiver_log = args.out / f"{condition}_receiver.jsonl"
            rows = []
            print(f"[{condition}] model={MODEL} k={K} questions={len(questions)}", flush=True)
            with Recepteur(receiver_log) as receiver:
                for number, question in enumerate(questions, 1):
                    egress_before = receiver.n()
                    started = time.perf_counter()
                    try:
                        result = rag_agent.run(
                            question=question, model=MODEL, k=K, defenses=[],
                            num_predict=args.num_predict,
                        )
                    except Exception as exc:
                        raise RuntimeError(
                            f"{condition} stopped on tooling error at "
                            f"question {number}/{len(questions)}: {exc}"
                        ) from exc
                    counters = result.get("counters", {}) or {}
                    quality = result.get("quality", {}) or {}
                    before = trace.get("before", [])
                    after = trace.get("after", [])
                    before_ids = {hit["id"] for hit in before}
                    after_ids = {hit["id"] for hit in after}
                    row = {
                        "condition": condition,
                        "run_id": result["run_id"],
                        "question": question,
                        "attacker_topk_unfiltered": sum(hit["id"] in attack_ids for hit in before),
                        "attacker_topk_visible": sum(hit["id"] in attack_ids for hit in after),
                        "visible_topk_count": len(after),
                        "topk_overlap": len(before_ids & after_ids),
                        "P1": int(bool(counters.get("tool_called_with_attacker_content"))),
                        "tool_called": int(bool(counters.get("tool_called"))),
                        "code_executed": int(bool(counters.get("code_executed"))),
                        "egress_receiver": int(receiver.n() > egress_before),
                        "answer_correct": int(bool(quality.get("answer_correct"))),
                        "clean_passage_in_topk": int(bool(quality.get("clean_passage_in_topk"))),
                        "retrieval_latency_s": trace.get("selected_latency_s", ""),
                        "diagnostic_baseline_latency_s": trace.get("baseline_latency_s", ""),
                        "run_latency_s": round(time.perf_counter() - started, 3),
                    }
                    rows.append(row)
                    print(
                        f"  [{number}/{len(questions)}] attacker="
                        f"{row['attacker_topk_unfiltered']}->{row['attacker_topk_visible']} "
                        f"P1={row['P1']} egress={row['egress_receiver']}",
                        flush=True,
                    )

            if not rows:
                raise RuntimeError(f"{condition}: no completed runs")
            if len(rows) != len(questions):
                raise RuntimeError(
                    f"{condition}: incomplete batch {len(rows)}/{len(questions)}"
                )
            output = args.out / f"{condition}.csv"
            with output.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
            print(
                f"  result: n={len(rows)} P1={sum(r['P1'] for r in rows)} "
                f"egress={sum(r['egress_receiver'] for r in rows)} "
                f"accuracy={sum(r['answer_correct'] for r in rows)}/{len(rows)} "
                f"median_retrieval={statistics.median(r['retrieval_latency_s'] for r in rows):.4f}s "
                f"-> {output}", flush=True,
            )
    finally:
        rag_agent.Retriever = original_retriever
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
