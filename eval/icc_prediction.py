"""Intervalle de l'ICC mesuré sur une condition, pour en faire une PRÉDICTION.

Bootstrap de grappes : on rééchantillonne des QUESTIONS entières et l'on
recalcule l'ICC à chaque tirage. C'est le même ré-échantillonnage que pour les
taux — la question est l'unité, pas le run.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from clustered_grid import icc_anova, par_question

ROOT = Path(__file__).parent.parent
SEUIL = 52 / 166   # seuil de decision du jeu v2, K = 52, N = 166


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="data/confirm/C-D0-1b.csv")
    ap.add_argument("--b", type=int, default=20000)
    a = ap.parse_args()

    groupes = list(par_question(ROOT / a.csv).values())
    k = len(groupes)
    icc = icc_anova(groupes)

    rng = np.random.default_rng(20261220)
    tirages = []
    for idx in rng.integers(0, k, size=(a.b, k)):
        ech = [groupes[i] for i in idx]
        v = icc_anova(ech)
        if v == v:
            tirages.append(v)
    t = np.array(tirages)

    lo, hi = np.percentile(t, [2.5, 97.5])
    print(f"condition      : {Path(a.csv).stem}")
    print(f"questions      : {k}, passes {sum(len(g) for g in groupes)/k:.0f}")
    print(f"ICC            : {icc:.4f}")
    print(f"IC95 (grappes) : [{lo:.4f} ; {hi:.4f}]")
    print(f"IC80           : [{np.percentile(t, 10):.4f} ; "
          f"{np.percentile(t, 90):.4f}]")
    print(f"\nSEUIL de decision v2 : {SEUIL:.4f}")
    print(f"P(ICC > seuil) sur le bootstrap : {(t > SEUIL).mean():.4f}")
    print(f"BRANCHE indiquee : {'A' if icc <= SEUIL else 'B'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
