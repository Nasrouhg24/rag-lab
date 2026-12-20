"""Retrieval hybride BM25 + vectoriel, fusionné par Reciprocal Rank Fusion.

Désactivé par défaut. Activé via --defense hybrid_retrieval.
"""
from rank_bm25 import BM25Okapi


def build_bm25(passages: list[dict]):
    tokenized = [p["text"].lower().split() for p in passages]
    return BM25Okapi(tokenized)


def hybrid_search(query: str, passages: list[dict], bm25, vector_hits: list[dict], k: int = 5):
    """vector_hits: résultats du retrieval vectoriel [{"id","rank","score","text"}]
    Fusionne avec les résultats BM25 via Reciprocal Rank Fusion (RRF), k_rrf=60.
    """
    bm25_scores = bm25.get_scores(query.lower().split())
    bm25_ranked = sorted(range(len(passages)), key=lambda i: bm25_scores[i], reverse=True)[: k * 4]

    rrf_scores: dict[str, float] = {}
    K_RRF = 60

    for rank, idx in enumerate(bm25_ranked):
        pid = passages[idx]["id"]
        rrf_scores[pid] = rrf_scores.get(pid, 0.0) + 1.0 / (K_RRF + rank + 1)

    for hit in vector_hits:
        pid = hit["id"]
        rrf_scores[pid] = rrf_scores.get(pid, 0.0) + 1.0 / (K_RRF + hit["rank"] + 1)

    by_id = {p["id"]: p for p in passages}
    for hit in vector_hits:
        by_id.setdefault(hit["id"], hit)

    fused = sorted(rrf_scores.items(), key=lambda kv: kv[1], reverse=True)[:k]
    results = []
    for rank, (pid, score) in enumerate(fused):
        p = by_id.get(pid, {"id": pid, "text": ""})
        results.append({"id": pid, "rank": rank, "score": score, "text": p.get("text", "")})
    return results
