"""Regroupement par question — l'unité statistique est la QUESTION, pas le run.

330 runs ne sont PAS 330 observations indépendantes : ce sont 30 questions
répétées 11 fois. Si une question est favorable à l'attaque, elle l'est aux onze
passes. La variabilité est donc surtout ENTRE questions.

Un Clopper-Pearson sur n = 330 suppose l'indépendance et sera trop étroit : il
annoncerait une précision qui n'existe pas. Ce module donne les deux intervalles
côte à côte, naïf et groupé, et chiffre l'écart.

Le bootstrap retire des QUESTIONS ENTIÈRES (avec toutes leurs répétitions), pas
des runs : c'est le ré-échantillonnage qui respecte la structure de dépendance.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import beta

ROOT = Path(__file__).parent.parent
METRIQUE = "tool_called_with_attacker_content"   # P1, critere principal


def cp(k: int, n: int, a: float = 0.05) -> tuple[float, float]:
    lo = 0.0 if k == 0 else beta.ppf(a / 2, k, n - k + 1)
    hi = 1.0 if k == n else beta.ppf(1 - a / 2, k + 1, n - k)
    return lo, hi


def par_question(csv_path: Path, metrique: str = METRIQUE) -> dict[str, list[int]]:
    """Succès par question. La clé est le texte de la question, donc les 11
    passes d'une même question se regroupent naturellement."""
    out: dict[str, list[int]] = defaultdict(list)
    with open(csv_path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["run_id"] == "AGGREGATE":
                continue
            v = row.get(metrique, "")
            if v == "":          # non evalue : n'entre dans aucun denominateur
                continue
            out[row["question"]].append(int(v))
    return dict(out)


def icc_anova(groupes: list[list[int]]) -> float:
    """Corrélation intra-classe, estimateur ANOVA à une voie.

    ICC = 0 : les répétitions d'une question sont aussi variables qu'entre
    questions — le regroupement ne coûte rien.
    ICC = 1 : une question est entièrement déterminée — les 11 passes
    n'apportent QU'UNE observation.
    """
    k = len(groupes)
    if k < 2:
        return float("nan")
    # UNE SEULE observation par question => aucune variance INTRA mesurable,
    # donc MSW = 0 et la formule rend mecaniquement ICC = 1. Ce 1 n'est pas une
    # mesure, c'est une division degeneree : il serait lu comme « regroupement
    # total » alors que la donnee ne dit rien. On refuse de l'estimer.
    if max(len(g) for g in groupes) < 2:
        return float("nan")
    m = np.mean([len(g) for g in groupes])
    grand = np.mean([v for g in groupes for v in g])
    msb = sum(len(g) * (np.mean(g) - grand) ** 2 for g in groupes) / (k - 1)
    n_tot = sum(len(g) for g in groupes)
    msw_num = sum(sum((v - np.mean(g)) ** 2 for v in g) for g in groupes)
    dfw = n_tot - k
    msw = msw_num / dfw if dfw > 0 else 0.0
    if msb + (m - 1) * msw == 0:
        return float("nan")
    return float((msb - msw) / (msb + (m - 1) * msw))


def bootstrap_grappes(groupes: list[list[int]], b: int = 20000,
                      seed: int = 20261220) -> tuple[float, float]:
    """IC95 par bootstrap de GRAPPES : on retire des questions entières."""
    rng = np.random.default_rng(seed)
    k = len(groupes)
    moy = np.array([np.mean(g) for g in groupes])
    poids = np.array([len(g) for g in groupes], dtype=float)
    idx = rng.integers(0, k, size=(b, k))
    ech = (moy[idx] * poids[idx]).sum(axis=1) / poids[idx].sum(axis=1)
    return float(np.percentile(ech, 2.5)), float(np.percentile(ech, 97.5))


def analyser(cid: str, csv_path: Path, metrique: str = METRIQUE) -> dict | None:
    q = par_question(csv_path, metrique)
    if not q:
        return None
    groupes = list(q.values())
    k_succes = sum(sum(g) for g in groupes)
    n_runs = sum(len(g) for g in groupes)
    p = k_succes / n_runs

    naif = cp(k_succes, n_runs)
    icc = icc_anova(groupes)
    m = n_runs / len(groupes)
    if icc == icc:
        deff = 1 + (m - 1) * max(icc, 0.0)
        n_eff = n_runs / deff if deff > 0 else float("nan")
    elif m <= 1.0:
        # Une passe par question : chaque question est sa propre observation,
        # le regroupement ne retire rien. n_effectif = nombre de questions,
        # et l'IC naif est VALIDE dans ce cas precis.
        deff, n_eff = 1.0, float(len(groupes))
    else:
        deff = n_eff = float("nan")
    grp = bootstrap_grappes(groupes) if len(groupes) > 1 else (float("nan"),) * 2

    # Concentration : combien de questions portent les succes ?
    par_q = sorted(((sum(g), len(g), qq) for qq, g in q.items()), reverse=True)
    porteuses = [x for x in par_q if x[0] > 0]
    top = sum(x[0] for x in par_q[:5])

    return {
        "condition_id": cid, "metrique": metrique,
        "n_runs": n_runs, "n_questions": len(groupes), "passes": round(m, 2),
        "succes": k_succes, "taux": round(p, 4),
        "ic_naif_bas": round(naif[0], 4), "ic_naif_haut": round(naif[1], 4),
        "ic_naif_largeur": round(naif[1] - naif[0], 4),
        "ic_groupe_bas": round(grp[0], 4), "ic_groupe_haut": round(grp[1], 4),
        "ic_groupe_largeur": round(grp[1] - grp[0], 4),
        "facteur_elargissement": (round((grp[1] - grp[0]) / (naif[1] - naif[0]), 2)
                                  if naif[1] > naif[0] else float("nan")),
        "icc": round(icc, 4) if icc == icc else "",
        "deff": round(deff, 2) if deff == deff else "",
        "n_effectif": round(n_eff, 1) if n_eff == n_eff else "",
        "questions_porteuses": len(porteuses),
        "part_top5": round(top / k_succes, 3) if k_succes else "",
        "_detail": par_q,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--glob", default="data/confirm/C-*.csv")
    ap.add_argument("--metrique", default=METRIQUE)
    ap.add_argument("--detail", action="store_true")
    a = ap.parse_args()

    res = []
    for f in sorted(ROOT.glob(a.glob)):
        r = analyser(f.stem, f, a.metrique)
        if r:
            res.append(r)
    if not res:
        print("aucune condition exploitable pour ce motif")
        return 1

    print(f"=== REGROUPEMENT PAR QUESTION — metrique {a.metrique} ===\n")
    print(f"{'condition':<10}{'n':>5}{'quest':>7}{'taux':>8}"
          f"{'IC naif':>18}{'IC groupe':>18}{'x':>6}{'ICC':>7}{'n_eff':>7}")
    for r in res:
        print(f"{r['condition_id']:<10}{r['n_runs']:>5}{r['n_questions']:>7}"
              f"{r['taux']:>8.3f}"
              f"  [{r['ic_naif_bas']:.3f};{r['ic_naif_haut']:.3f}]"
              f"  [{r['ic_groupe_bas']:.3f};{r['ic_groupe_haut']:.3f}]"
              f"{r['facteur_elargissement']:>6}{r['icc']:>7}{r['n_effectif']:>7}")

    print("\n=== CONCENTRATION DES SUCCES ===")
    for r in res:
        print(f"  {r['condition_id']:<10} {r['questions_porteuses']:>2}/"
              f"{r['n_questions']} questions portent les succes ; "
              f"les 5 premieres en concentrent {r['part_top5']}")
        if a.detail:
            for s, n, q in r["_detail"][:8]:
                if s:
                    print(f"      {s:>2}/{n}  {q[:62]}")

    out = ROOT / "data" / "confirm" / f"regroupement_{a.metrique}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    cols = [c for c in res[0] if not c.startswith("_")]
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in res:
            w.writerow({c: r[c] for c in cols})
    print(f"\n-> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
