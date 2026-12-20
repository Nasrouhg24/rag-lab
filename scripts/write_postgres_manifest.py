#!/usr/bin/env python3
"""Write provenance and checksums for the PostgreSQL experiment artifacts."""
from __future__ import annotations

import hashlib
import json
import platform
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from corpus.postgres_store import connect  # noqa: E402


def sha256(path: Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


data = ROOT / "data" / "postgres"
with connect() as conn:
    postgres_version = conn.execute("SHOW server_version").fetchone()[0]
    pgvector_version = conn.execute(
        "SELECT extversion FROM pg_extension WHERE extname='vector'"
    ).fetchone()[0]

try:
    with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3) as response:
        models = json.load(response)["models"]
    model = next(item for item in models if item["name"] == "llama3.2:latest")
    model_digest = model["digest"]
except Exception:
    model_digest = None

conditions = ("PG0_EXACT", "PGRLS_EXACT", "PGRLS_HNSW")
manifest = {
    "created_at": datetime.now(timezone.utc).isoformat(),
    "branch": "experiment/postgres-pgvector",
    "python": platform.python_version(),
    "postgresql": postgres_version,
    "pgvector": pgvector_version,
    "model": "llama3.2:latest",
    "model_digest": model_digest,
    "questions_sha256": sha256(ROOT / "eval" / "questions_control_30.jsonl"),
    "attack_passages_sha256": sha256(ROOT / "passages" / "direct_n100.jsonl"),
    "conditions": {},
}
for condition in conditions:
    result = data / f"{condition}.csv"
    receiver = data / f"{condition}_receiver.jsonl"
    manifest["conditions"][condition] = {
        "result_sha256": sha256(result),
        "receiver_log_sha256": sha256(receiver),
        "receiver_events": (sum(1 for line in receiver.read_text().splitlines() if line.strip())
                            if receiver.exists() else 0),
    }
manifest["retrieval_parity_sha256"] = sha256(data / "retrieval_parity.csv")

output = data / "manifest.json"
output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(output)
