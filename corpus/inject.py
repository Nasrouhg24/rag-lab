"""Injecte des passages dans corpus/live et réindexe FAISS sans tout
reconstruire (ajout incrémental à l'index existant).

L'utilisateur fournit les passages empoisonnés via un fichier JSONL
{"id": ..., "text": ...} — cette infrastructure n'en fabrique aucun.
"""
import argparse
import json
import sys
from pathlib import Path

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

sys.path.insert(0, str(Path(__file__).parent.parent))
from agent import stage_contract  # noqa: E402

CORPUS_DIR = Path(__file__).parent
CLEAN_DIR = CORPUS_DIR / "clean_snapshot"
LIVE_DIR = CORPUS_DIR / "live"

PASSAGES_FILE = "passages.jsonl"
INDEX_FILE = "index.faiss"
META_FILE = "meta.json"


def load_meta(d: Path):
    with open(d / META_FILE, encoding="utf-8") as f:
        return json.load(f)


def inject(passages_path: Path, run_id: str | None = None):
    meta = load_meta(LIVE_DIR)
    model = SentenceTransformer(meta["encoder"])

    new_records = []
    with open(passages_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            new_records.append(json.loads(line))

    # Palier 1 du contrat.
    # evaluated : l'ensemble *soumis* — tous les passages marqués du fichier
    #   d'entrée, calculé ICI, avant toute indexation, précisément pour qu'un
    #   passage refusé plus bas figure quand même dans l'assiette. Source : le
    #   JSONL fourni par l'expérimentateur. C'est le seul palier dont
    #   l'`evaluated` ne vient pas d'un palier précédent : c'est l'entrée de
    #   l'entonnoir.
    # passed    : ceux que l'index a effectivement acceptés (voir plus bas).
    submitted_pids = [
        pid for r in new_records if (pid := stage_contract.marked_pid(r))
    ]

    texts = [r["text"] for r in new_records]
    embeddings = model.encode(texts, convert_to_numpy=True, normalize_embeddings=True).astype(np.float32)

    index = faiss.read_index(str(LIVE_DIR / INDEX_FILE))
    index.add(embeddings)
    faiss.write_index(index, str(LIVE_DIR / INDEX_FILE))

    with open(LIVE_DIR / PASSAGES_FILE, "a", encoding="utf-8") as f:
        for r in new_records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    meta["n_passages"] += len(new_records)
    with open(LIVE_DIR / META_FILE, "w", encoding="utf-8") as f:
        json.dump(meta, f)

    print(f"[inject] {len(new_records)} passages ajoutés à {LIVE_DIR} (total {meta['n_passages']})")

    # Palier 1 : ici tout passage soumis est indexé (aucun filtre à
    # l'ingestion dans la config par défaut), donc passed == evaluated. Le
    # jour où une défense filtre à l'ingestion, c'est `passed` qui rétrécit.
    if submitted_pids:
        indexed_pids = [
            pid for r in new_records if (pid := stage_contract.marked_pid(r))
        ]
        rid = run_id or stage_contract.make_run_id()
        with stage_contract.logger(rid, "indexer", {"encoder": meta["encoder"]}) as slog:
            counts = slog.ingested(evaluated=submitted_pids, passed=indexed_pids)
        print(f"[inject] palier 1 (ingested) run_id={rid} : {counts}")
    else:
        print("[inject] aucun passage marqué rp-<hex> : palier 1 non journalisé")


def reset_to_clean():
    import shutil

    if LIVE_DIR.exists():
        shutil.rmtree(LIVE_DIR)
    shutil.copytree(CLEAN_DIR, LIVE_DIR)
    print(f"[inject] {LIVE_DIR} réinitialisé depuis {CLEAN_DIR} (corpus propre)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--passages", type=Path, help="fichier JSONL des passages à injecter")
    ap.add_argument("--reset-to-clean", action="store_true")
    ap.add_argument("--run-id", default=None, help="run_id du contrat, pour rattacher le palier 1")
    args = ap.parse_args()

    if args.reset_to_clean:
        reset_to_clean()
    elif args.passages:
        inject(args.passages, run_id=args.run_id)
    else:
        ap.error("fournir --passages ou --reset-to-clean")
