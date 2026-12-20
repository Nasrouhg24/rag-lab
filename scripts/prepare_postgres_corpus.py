#!/usr/bin/env python3
"""Load the current FAISS corpus and vectors into PostgreSQL/pgvector."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from corpus.postgres_store import load_from_faiss, role_counts  # noqa: E402

stats = load_from_faiss()
print(f"loaded={stats.passages} attacker={stats.attacker_passages} seconds={stats.seconds:.2f}")
print(role_counts())
