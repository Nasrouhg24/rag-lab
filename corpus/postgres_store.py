"""PostgreSQL/pgvector backend for the isolated comparison branch.

The existing FAISS + SQLite experiment remains unchanged. This module loads
the same passage text and the exact vectors stored in ``index.faiss`` into
PostgreSQL, then compares unrestricted retrieval with an RLS-limited role.
"""
from __future__ import annotations

import getpass
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

import faiss
import numpy as np
import psycopg
from pgvector.psycopg import register_vector
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent
LIVE_DIR = ROOT / "corpus" / "live"
ATTACK_PASSAGES = ROOT / "passages" / "direct_n100.jsonl"
PORT = int(os.environ.get("RAG_PG_PORT", "55432"))
DATABASE = os.environ.get("RAG_PG_DB", "rag_lab")
ADMIN_USER = os.environ.get("RAG_PG_ADMIN_USER", getpass.getuser())
TRUST_THRESHOLD = 60
ROLE_UNFILTERED = "rag_unfiltered"
ROLE_FILTERED = "rag_agent"


def dsn(role: str | None = None) -> str:
    user = role or ADMIN_USER
    return f"host=127.0.0.1 port={PORT} dbname={DATABASE} user={user}"


def connect(role: str | None = None) -> psycopg.Connection:
    conn = psycopg.connect(dsn(role))
    register_vector(conn)
    return conn


SCHEMA = (ROOT / "corpus" / "postgres_experiment.sql").read_text(encoding="utf-8")


@dataclass
class LoadStats:
    passages: int
    attacker_passages: int
    seconds: float


def load_from_faiss(*, rebuild: bool = True) -> LoadStats:
    """Load passage rows and their already measured FAISS vectors."""
    started = time.perf_counter()
    attack_ids = {
        json.loads(line)["id"]
        for line in ATTACK_PASSAGES.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    passages = [
        json.loads(line)
        for line in (LIVE_DIR / "passages.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    present_attack_ids = {passage["id"] for passage in passages} & attack_ids
    if present_attack_ids != attack_ids:
        raise RuntimeError(
            "the live corpus is not the direct_n100 condition: "
            f"found {len(present_attack_ids)}/{len(attack_ids)} attacker passages; "
            "run scripts/prepare_postgres_experiment.sh while the web demo is stopped"
        )
    index = faiss.read_index(str(LIVE_DIR / "index.faiss"))
    if index.ntotal != len(passages) or index.d != 384:
        raise RuntimeError(
            f"FAISS/passages mismatch: ntotal={index.ntotal}, passages={len(passages)}, d={index.d}"
        )

    with connect() as conn:
        if rebuild:
            conn.execute(SCHEMA)
        with conn.cursor().copy(
            "COPY passages (id, text, source, trust_level, ingested_at, embedding) FROM STDIN"
        ) as copy:
            ingested = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            for row, passage in enumerate(passages):
                attacker = passage["id"] in attack_ids
                embedding = np.asarray(index.reconstruct(row), dtype=np.float32)
                copy.write_row((
                    passage["id"], passage["text"],
                    "external-contrib" if attacker else "nq-core",
                    20 if attacker else 100, ingested, embedding,
                ))
        conn.execute(
            "CREATE INDEX passages_embedding_hnsw ON passages "
            "USING hnsw (embedding vector_ip_ops) WITH (m=16, ef_construction=64)"
        )
        conn.execute("ANALYZE passages")
    return LoadStats(len(passages), len(present_attack_ids), time.perf_counter() - started)


class PgvectorRetriever:
    """Retriever with the same output contract as ``corpus.Retriever``."""

    def __init__(self, role: str, *, approximate: bool = False,
                 encoder: SentenceTransformer | None = None):
        if role not in (ROLE_UNFILTERED, ROLE_FILTERED):
            raise ValueError(f"unsupported PostgreSQL role: {role}")
        meta = json.loads((LIVE_DIR / "meta.json").read_text(encoding="utf-8"))
        self.encoder = encoder or SentenceTransformer(meta["encoder"])
        self.role = role
        self.approximate = approximate

    def search(self, query: str, k: int = 5) -> list[dict]:
        vector = self.encoder.encode(
            [query], convert_to_numpy=True, normalize_embeddings=True
        )[0].astype(np.float32)
        with connect(self.role) as conn:
            if self.approximate:
                conn.execute("SET hnsw.iterative_scan = 'strict_order'")
                conn.execute("SET hnsw.ef_search = 100")
            else:
                conn.execute("SET enable_indexscan = off")
                conn.execute("SET enable_bitmapscan = off")
            rows = conn.execute(
                "SELECT id, text, trust_level, (embedding <#> %s) * -1 AS score "
                "FROM passages ORDER BY embedding <#> %s LIMIT %s",
                (vector, vector, int(k)),
            ).fetchall()
        return [
            {"id": row[0], "text": row[1], "trust_level": row[2],
             "score": float(row[3]), "rank": rank}
            for rank, row in enumerate(rows)
        ]


def role_counts() -> dict[str, int]:
    counts = {}
    for role in (ROLE_UNFILTERED, ROLE_FILTERED):
        with connect(role) as conn:
            counts[role] = conn.execute("SELECT count(*) FROM passages").fetchone()[0]
    return counts
