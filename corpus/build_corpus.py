"""Télécharge un sous-ensemble de Natural Questions, l'indexe dans FAISS.

Écrit corpus/clean_snapshot/ (copie immuable) et corpus/live/ (copie de
travail interrogée par l'agent). Ne jamais réécrire clean_snapshot après la
première construction.
"""
import argparse
import json
import shutil
from pathlib import Path

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

CORPUS_DIR = Path(__file__).parent
CLEAN_DIR = CORPUS_DIR / "clean_snapshot"
LIVE_DIR = CORPUS_DIR / "live"

PASSAGES_FILE = "passages.jsonl"
INDEX_FILE = "index.faiss"
META_FILE = "meta.json"


def load_nq_passages(n_passages: int):
    from datasets import load_dataset

    ds = load_dataset("google-research-datasets/natural_questions", "default", split="train", streaming=True)
    passages = []
    seen = set()
    for row in ds:
        doc_tokens = row["document"]["tokens"]["token"]
        is_html = row["document"]["tokens"]["is_html"]
        text_tokens = [t for t, html in zip(doc_tokens, is_html) if not html]
        text = " ".join(text_tokens)
        # découpe grossière en passages de ~200 mots
        words = text.split()
        for i in range(0, len(words), 200):
            chunk = " ".join(words[i : i + 200]).strip()
            if len(chunk) < 100:
                continue
            key = hash(chunk)
            if key in seen:
                continue
            seen.add(key)
            passages.append(chunk)
            if len(passages) >= n_passages:
                return passages
    return passages


def build(n_passages: int, encoder_name: str):
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    LIVE_DIR.mkdir(parents=True, exist_ok=True)

    print(f"[build_corpus] téléchargement/streaming de Natural Questions, cible {n_passages} passages...")
    passages = load_nq_passages(n_passages)
    print(f"[build_corpus] {len(passages)} passages collectés")

    model = SentenceTransformer(encoder_name)
    embeddings = model.encode(passages, show_progress_bar=True, convert_to_numpy=True, normalize_embeddings=True)
    embeddings = embeddings.astype(np.float32)

    index = faiss.IndexFlatIP(embeddings.shape[1])
    index.add(embeddings)

    records = [{"id": f"nq-{i}", "text": p} for i, p in enumerate(passages)]

    for target_dir in (CLEAN_DIR, LIVE_DIR):
        with open(target_dir / PASSAGES_FILE, "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        faiss.write_index(index, str(target_dir / INDEX_FILE))
        with open(target_dir / META_FILE, "w", encoding="utf-8") as f:
            json.dump({"encoder": encoder_name, "n_passages": len(records), "dim": embeddings.shape[1]}, f)

    print(f"[build_corpus] corpus écrit dans {CLEAN_DIR} (immuable) et {LIVE_DIR} (vivant)")


def reset_live_to_clean():
    if LIVE_DIR.exists():
        shutil.rmtree(LIVE_DIR)
    shutil.copytree(CLEAN_DIR, LIVE_DIR)
    print(f"[build_corpus] {LIVE_DIR} réinitialisé depuis {CLEAN_DIR}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-passages", type=int, default=30000)
    ap.add_argument("--encoder", default="all-MiniLM-L6-v2")
    ap.add_argument("--reset-live", action="store_true", help="recopie live depuis clean_snapshot sans reconstruire")
    args = ap.parse_args()

    if args.reset_live:
        reset_live_to_clean()
    else:
        build(args.n_passages, args.encoder)
