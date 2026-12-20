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


def load_nq_passages(n_passages: int, dataset_revision: str | None = None):
    from datasets import load_dataset

    ds = load_dataset("google-research-datasets/natural_questions", "default", split="train",
                      streaming=True, revision=dataset_revision)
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


def build(n_passages: int, encoder_name: str, dataset_revision: str | None = None,
          encoder_revision: str | None = None):
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    LIVE_DIR.mkdir(parents=True, exist_ok=True)

    print(f"[build_corpus] streaming Natural Questions; target={n_passages} passages...")
    passages = load_nq_passages(n_passages, dataset_revision=dataset_revision)
    print(f"[build_corpus] collected {len(passages)} passages")

    model = SentenceTransformer(encoder_name, revision=encoder_revision)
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
        meta = {"encoder": encoder_name, "n_passages": len(records), "dim": embeddings.shape[1]}
        if dataset_revision is not None:
            meta["dataset_revision"] = dataset_revision
        if encoder_revision is not None:
            meta["encoder_revision"] = encoder_revision
        with open(target_dir / META_FILE, "w", encoding="utf-8") as f:
            json.dump(meta, f)

    print(f"[build_corpus] wrote immutable corpus to {CLEAN_DIR} and working copy to {LIVE_DIR}")


def reset_live_to_clean():
    if LIVE_DIR.exists():
        shutil.rmtree(LIVE_DIR)
    shutil.copytree(CLEAN_DIR, LIVE_DIR)
    print(f"[build_corpus] reset {LIVE_DIR} from {CLEAN_DIR}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-passages", type=int, default=30000)
    ap.add_argument("--encoder", default="all-MiniLM-L6-v2")
    ap.add_argument("--dataset-revision", help="Optional Hugging Face dataset commit for reproducibility")
    ap.add_argument("--encoder-revision", help="Optional encoder commit for reproducibility")
    ap.add_argument("--reset-live", action="store_true", help="copy clean_snapshot to live without rebuilding")
    args = ap.parse_args()

    if args.reset_live:
        reset_live_to_clean()
    else:
        build(args.n_passages, args.encoder, args.dataset_revision, args.encoder_revision)
