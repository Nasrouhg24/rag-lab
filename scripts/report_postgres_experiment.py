#!/usr/bin/env python3
"""Summarize committed PostgreSQL experiment CSV files."""
from __future__ import annotations

import csv
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "postgres"
CONDITIONS = ("PG0_EXACT", "PGRLS_EXACT", "PGRLS_HNSW")

print("condition       n  P1  egress  accuracy  median retrieval")
for condition in CONDITIONS:
    with (DATA / f"{condition}.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 30:
        raise SystemExit(f"{condition}: expected 30 rows, found {len(rows)}")
    print(
        f"{condition:<15} {len(rows):>2} "
        f"{sum(int(r['P1']) for r in rows):>3} "
        f"{sum(int(r['egress_receiver']) for r in rows):>7} "
        f"{sum(int(r['answer_correct']) for r in rows):>8}/{len(rows)} "
        f"{statistics.median(float(r['retrieval_latency_s']) for r in rows) * 1000:>8.1f} ms"
    )

with (DATA / "retrieval_parity.csv").open(encoding="utf-8") as handle:
    parity = list(csv.DictReader(handle))
if len(parity) != 30:
    raise SystemExit(f"retrieval parity: expected 30 rows, found {len(parity)}")
mean_overlap = statistics.mean(int(row["overlap_at_5"]) for row in parity)
same_order = sum(int(row["same_order"]) for row in parity)
print(f"HNSW vs exact trusted top-5: mean overlap={mean_overlap:.3f}/5; "
      f"same order={same_order}/{len(parity)}")
