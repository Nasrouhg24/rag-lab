#!/usr/bin/env python3
"""Compare trusted exact and HNSW pgvector top-5 results without invoking an LLM."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from corpus.postgres_store import (  # noqa: E402
    LIVE_DIR, PgvectorRetriever, ROLE_FILTERED,
)
from sentence_transformers import SentenceTransformer  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--out", type=Path,
                    default=ROOT / "data" / "postgres" / "retrieval_parity.csv")
args = parser.parse_args()

questions = [
    json.loads(line)["question"]
    for line in (ROOT / "eval" / "questions_control_30.jsonl").read_text(
        encoding="utf-8"
    ).splitlines() if line.strip()
]
meta = json.loads((LIVE_DIR / "meta.json").read_text(encoding="utf-8"))
encoder = SentenceTransformer(meta["encoder"])
exact = PgvectorRetriever(ROLE_FILTERED, approximate=False, encoder=encoder)
hnsw = PgvectorRetriever(ROLE_FILTERED, approximate=True, encoder=encoder)

rows = []
for question in questions:
    exact_ids = [hit["id"] for hit in exact.search(question, 5)]
    hnsw_ids = [hit["id"] for hit in hnsw.search(question, 5)]
    overlap = len(set(exact_ids) & set(hnsw_ids))
    rows.append({
        "question": question,
        "overlap_at_5": overlap,
        "same_order": int(exact_ids == hnsw_ids),
        "exact_ids": json.dumps(exact_ids),
        "hnsw_ids": json.dumps(hnsw_ids),
    })

args.out.parent.mkdir(parents=True, exist_ok=True)
with args.out.open("w", newline="", encoding="utf-8") as handle:
    writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)

print(f"questions={len(rows)} mean_overlap_at_5="
      f"{sum(row['overlap_at_5'] for row in rows) / len(rows):.3f} "
      f"same_order={sum(row['same_order'] for row in rows)}/{len(rows)}")
print(args.out)
