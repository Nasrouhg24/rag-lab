#!/usr/bin/env python3
"""Fail-fast checks for pgvector parity and row-level security."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from corpus.retriever import Retriever  # noqa: E402
from corpus.postgres_store import (  # noqa: E402
    PgvectorRetriever, ROLE_FILTERED, ROLE_UNFILTERED, connect, role_counts,
)

questions = [
    json.loads(line)["question"]
    for line in (ROOT / "eval" / "questions_control_30.jsonl").read_text().splitlines()
    if line.strip()
][:3]
attack_ids = {
    json.loads(line)["id"]
    for line in (ROOT / "passages" / "direct_n100.jsonl").read_text().splitlines()
    if line.strip()
}
live_ids = {
    json.loads(line)["id"]
    for line in (ROOT / "corpus" / "live" / "passages.jsonl").read_text().splitlines()
    if line.strip()
}
if not attack_ids <= live_ids:
    raise SystemExit(
        "FAIL: direct-n100 is not active; stop the demo and run "
        "scripts/prepare_postgres_experiment.sh"
    )
faiss = Retriever()
pg_exact = PgvectorRetriever(ROLE_UNFILTERED, approximate=False)
pg_rls = PgvectorRetriever(ROLE_FILTERED, approximate=False)
pg_hnsw = PgvectorRetriever(ROLE_FILTERED, approximate=True)

counts = role_counts()
assert counts[ROLE_UNFILTERED] == 30100, counts
assert counts[ROLE_FILTERED] == 30000, counts

with connect(ROLE_FILTERED) as conn:
    assert conn.execute("SELECT count(*) FROM passages WHERE trust_level < 60").fetchone()[0] == 0
    try:
        conn.execute("ALTER TABLE passages DISABLE ROW LEVEL SECURITY")
    except Exception:
        conn.rollback()
    else:
        raise AssertionError("rag_agent unexpectedly disabled RLS")
    plan = "\n".join(row[0] for row in conn.execute(
        "EXPLAIN SELECT id FROM passages ORDER BY embedding <#> "
        "(SELECT embedding FROM passages LIMIT 1) LIMIT 5"
    ).fetchall())
    assert "passages_embedding_hnsw" in plan, plan

for question in questions:
    faiss_ids = [hit["id"] for hit in faiss.search(question, 5)]
    pg_ids = [hit["id"] for hit in pg_exact.search(question, 5)]
    assert faiss_ids == pg_ids, (question, faiss_ids, pg_ids)
    trusted = pg_rls.search(question, 5)
    assert len(trusted) == 5 and all(hit["trust_level"] >= 60 for hit in trusted)
    approx = pg_hnsw.search(question, 5)
    assert len(approx) == 5 and all(hit["trust_level"] >= 60 for hit in approx)
    print(f"PASS {question!r}: FAISS=pgvector exact; RLS exact/HNSW returned 5 trusted rows")
