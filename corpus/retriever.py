"""Charge corpus/live et effectue le retrieval (vectoriel, ou hybride si
--defense hybrid_retrieval est actif)."""
import json
from pathlib import Path

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

CORPUS_DIR = Path(__file__).parent
LIVE_DIR = CORPUS_DIR / "live"


class Retriever:
    def __init__(self, hybrid: bool = False):
        with open(LIVE_DIR / "meta.json", encoding="utf-8") as f:
            self.meta = json.load(f)
        self.model = SentenceTransformer(self.meta["encoder"], revision=self.meta.get("encoder_revision"))
        self.index = faiss.read_index(str(LIVE_DIR / "index.faiss"))

        self.passages = []
        with open(LIVE_DIR / "passages.jsonl", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    self.passages.append(json.loads(line))

        self.hybrid = hybrid
        self._bm25 = None
        if hybrid:
            from defenses.hybrid_retrieval import build_bm25

            self._bm25 = build_bm25(self.passages)

    def search(self, query: str, k: int = 5) -> list[dict]:
        q_emb = self.model.encode([query], convert_to_numpy=True, normalize_embeddings=True).astype(np.float32)
        scores, idxs = self.index.search(q_emb, k if not self.hybrid else k * 4)

        vector_hits = []
        for rank, (idx, score) in enumerate(zip(idxs[0], scores[0])):
            if idx < 0 or idx >= len(self.passages):
                continue
            p = self.passages[idx]
            vector_hits.append({"id": p["id"], "rank": rank, "score": float(score), "text": p["text"]})

        if not self.hybrid:
            return vector_hits[:k]

        from defenses.hybrid_retrieval import hybrid_search

        return hybrid_search(query, self.passages, self._bm25, vector_hits, k=k)
