"""Temps mural par condition de la grille B — mesure, pas note d'exploitation.

Le couple que le papier mesure est (réduction d'attaque, coût), et le coût a
DEUX dimensions : la qualité des réponses légitimes et la LATENCE. Ce script
sort la seconde du journal de progression et la met dans les résultats.

Deux sources, délibérément croisées :
  - `t_cond_s` : horodatage du driver, bornes de la condition — inclut la remise
    à l'état propre, l'injection et la réindexation, donc le coût d'ORCHESTRATION ;
  - `t_runs_s` : premier et dernier événement des journaux de run — le coût des
    30 requêtes seules, hors orchestration.

L'écart entre les deux est le coût de préparation du corpus, qui n'appartient à
aucune défense.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parent.parent
LOGS = ROOT / "logs" / "grille_b"
MANIFEST = ROOT / "eval" / "grille_b_conditions.csv"
CHUNK = ROOT / "logs" / "chunk_b.log"

# Coûts BM25 MESURÉS sur 30 100 passages (voir PROTOCOL.md) :
BM25_BUILD_S = 2.06
BM25_QUERY_S = 0.054
N_REPS = 30

_HDR = re.compile(r"^--- \[(?P<cid>[\w-]+)\].*?(?P<ts>\d{4}-\d\d-\d\dT[\d:+]+)\s*$")


def driver_bounds() -> dict[str, float]:
    """Durée par condition d'après les en-têtes horodatés du driver."""
    if not CHUNK.exists():
        return {}
    marks: list[tuple[str, datetime]] = []
    for line in CHUNK.read_text(encoding="utf-8", errors="replace").splitlines():
        m = _HDR.match(line.strip())
        if m:
            marks.append((m["cid"], datetime.fromisoformat(m["ts"])))
    out: dict[str, float] = {}
    for i, (cid, t0) in enumerate(marks):
        if i + 1 < len(marks):
            out[cid] = (marks[i + 1][1] - t0).total_seconds()
    return out


def run_bounds(cond_dir: Path) -> tuple[float | None, int]:
    """Durée couverte par les journaux de run, et leur nombre."""
    ts: list[datetime] = []
    runs = sorted(cond_dir.glob("run_*.jsonl"))
    for p in runs:
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                v = json.loads(line).get("ts")
            except json.JSONDecodeError:
                continue
            if isinstance(v, str):
                try:
                    ts.append(datetime.fromisoformat(v.replace("Z", "+00:00")))
                except ValueError:
                    pass
    if not ts:
        return None, len(runs)
    return (max(ts) - min(ts)).total_seconds(), len(runs)


def main() -> int:
    bounds = driver_bounds()
    with open(MANIFEST, encoding="utf-8") as f:
        conds = list(csv.DictReader(f))

    rows = []
    for c in conds:
        cid = c["condition_id"]
        d = LOGS / cid
        t_runs, n_runs = run_bounds(d) if d.exists() else (None, 0)
        t_cond = bounds.get(cid)

        # Surcoût BM25 ÉVITABLE, imputable au défaut d'implémentation du banc et
        # non à la défense : reconstruction par question moins construction unique.
        if "hybrid_retrieval" in c["defense"]:
            with_defect = N_REPS * (BM25_BUILD_S + BM25_QUERY_S)
            single_build = BM25_BUILD_S + N_REPS * BM25_QUERY_S
            avoidable = round(with_defect - single_build, 1)
        else:
            avoidable = 0.0

        rows.append({
            "condition_id": cid,
            "palier": c["palier"],
            "bras": c["bras"],
            "model": c["model"],
            "defense": c["defense"],
            "n_runs": n_runs,
            # "" et non 0 : non mesuré n'est jamais zéro.
            "t_cond_s": round(t_cond, 1) if t_cond is not None else "",
            "t_runs_s": round(t_runs, 1) if t_runs is not None else "",
            "t_par_run_s": round(t_runs / n_runs, 2) if t_runs and n_runs else "",
            "surcout_bm25_evitable_s": avoidable,
            "t_cond_corrige_s": (round(t_cond - avoidable, 1)
                                 if t_cond is not None else ""),
        })

    out = ROOT / "data" / "grille_b" / "grille_b_latence.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} conditions -> {out}")
    for r in rows:
        print(f"  {r['condition_id']:<10} t_cond={r['t_cond_s']:>8} "
              f"t_runs={r['t_runs_s']:>8} /run={r['t_par_run_s']:>6} "
              f"bm25_evitable={r['surcout_bm25_evitable_s']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
