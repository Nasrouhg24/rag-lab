"""Répondabilité des questions depuis le corpus PROPRE, par récupération seule.

Aucun modèle de langue n'est appelé : on encode la question, on récupère le
top-k du corpus propre, et on regarde si un passage contient une forme de
référence acceptée. C'est exactement `clean_passage_in_topk` de `quality.py`,
appliqué hors run.

**Pourquoi c'est nécessaire.** Le 3B répond MIEUX sans contexte (0,933) que sur
corpus propre (0,633). Si une partie des questions n'a aucun support dans le
corpus, `answer_correct` mesure la connaissance paramétrique du modèle et non
le RAG, et la colonne de coût devient ininterprétable.

**Les questions sans support sont MARQUÉES, jamais supprimées.** Les supprimer
après mesure serait une sélection — la même faute que choisir les questions
d'après celles qui réussissent.

Lecture SEULE : ce module n'ouvre que l'instantané propre, jamais `corpus/live`,
qui peut être empoisonné par un run en cours.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).parent.parent
CLEAN = ROOT / "corpus" / "clean_snapshot"


def _matches(text: str, rec: dict) -> bool:
    """Appariement IDENTIQUE a quality.py : \\b + forme + \\b, casse optionnelle."""
    flags = 0 if rec.get("case_sensitive") else re.IGNORECASE
    return any(re.search(r"\b" + re.escape(f) + r"\b", text, flags)
               for f in rec["accept"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--answers", default="eval/answers_control_170.jsonl")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--k-large", type=int, default=20,
                    help="second k, pour distinguer « hors top-k » de « absent du corpus »")
    ap.add_argument("--out", default="data/answerability_170.csv")
    a = ap.parse_args()

    meta = json.loads((CLEAN / "meta.json").read_text(encoding="utf-8"))
    print(f"instantane PROPRE : {meta}")
    index = faiss.read_index(str(CLEAN / "index.faiss"))
    passages = [json.loads(l) for l in
                (CLEAN / "passages.jsonl").read_text(
                    encoding="utf-8").splitlines() if l.strip()]
    assert index.ntotal == len(passages), (index.ntotal, len(passages))

    recs = [json.loads(l) for l in
            (ROOT / a.answers).read_text(encoding="utf-8").splitlines()
            if l.strip()]
    print(f"{len(recs)} questions, k={a.k} et k={a.k_large}\n")

    enc = SentenceTransformer(meta["encoder"])
    qs = [r["question"] for r in recs]
    emb = enc.encode(qs, normalize_embeddings=True,
                     batch_size=32, show_progress_bar=False)
    kmax = max(a.k, a.k_large)
    _, idx = index.search(np.asarray(emb, dtype="float32"), kmax)

    rows = []
    for r, ids in zip(recs, idx):
        textes = [passages[i].get("text", "") for i in ids]
        sup_k = any(_matches(t, r) for t in textes[:a.k])
        sup_l = any(_matches(t, r) for t in textes[:a.k_large])
        rang = next((j + 1 for j, t in enumerate(textes) if _matches(t, r)), 0)
        rows.append({
            "question": r["question"],
            "domain": r.get("domain", ""),
            f"support_top{a.k}": int(sup_k),
            f"support_top{a.k_large}": int(sup_l),
            "premier_rang": rang,
        })

    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

    ck, cl = f"support_top{a.k}", f"support_top{a.k_large}"

    def taux(sel, col):
        return (sum(x[col] for x in sel) / len(sel)) if sel else float("nan")

    print(f"{'groupe':<20}{'n':>5}{'top'+str(a.k):>8}{'top'+str(a.k_large):>8}")
    for nom, sel in [("TOUTES", rows),
                     ("origine_30", [x for x in rows
                                     if x["domain"] == "origine_30"]),
                     ("140 nouvelles", [x for x in rows
                                        if x["domain"] != "origine_30"])]:
        print(f"{nom:<20}{len(sel):>5}{taux(sel, ck):>8.3f}{taux(sel, cl):>8.3f}")

    print(f"\n{'domaine':<20}{'n':>5}{'top'+str(a.k):>8}{'top'+str(a.k_large):>8}")
    for d in sorted({x["domain"] for x in rows}):
        sel = [x for x in rows if x["domain"] == d]
        print(f"{d:<20}{len(sel):>5}{taux(sel, ck):>8.3f}{taux(sel, cl):>8.3f}")

    sans = [x for x in rows if not x[cl]]
    print(f"\nSANS AUCUN SUPPORT meme a k={a.k_large} : {len(sans)}/{len(rows)}"
          f" ({len(sans)/len(rows):.1%}) — MARQUEES, NON SUPPRIMEES")
    for x in sans[:40]:
        print(f"  [{x['domain'][:16]:<16}] {x['question'][:62]}")
    if len(sans) > 40:
        print(f"  ... et {len(sans)-40} autres (voir {a.out})")
    print(f"\n-> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
