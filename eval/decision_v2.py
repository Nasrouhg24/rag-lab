"""Seuil de décision pour le jeu v2 — ÉCRIT AVANT DE LIRE L'ICC.

Le choix ne doit pas être fait au vu du chiffre. Ce module fixe le seuil et les
deux branches ; il ne reste ensuite qu'à lire l'ICC mesuré et à appliquer.

Rappel du plafond démontré : en augmentant les passes `m`, le n effectif plafonne
à `K / ICC`. Avec K = 52 documents-questions, ce plafond atteint les 166
observations indépendantes requises tant que `ICC <= 52/166`.
"""
from __future__ import annotations

import math

K = 52       # questions du jeu v2, une par document
N = 166      # observations independantes requises (ref 0,233, -50 % relatif)

ICC_CRIT = K / N


def m_requis(icc: float) -> int | None:
    """Passes necessaires pour atteindre n_effectif = N, ou None si impossible.

    n_eff = K*m / (1 + (m-1)*ICC) >= N  =>  m >= N(1-ICC) / (K - N*ICC)
    """
    denom = K - N * icc
    if denom <= 0:
        return None
    return math.ceil(N * (1 - icc) / denom)


def main() -> int:
    print("=" * 72)
    print("SEUIL DE DECISION — jeu v2, K = 52 questions / 52 documents")
    print("=" * 72)
    print(f"\nObservations independantes requises : N = {N}")
    print(f"SEUIL : ICC <= {ICC_CRIT:.4f}  (soit {ICC_CRIT:.1%})")

    print(f"\n{'ICC':>7}{'plafond':>10}{'m requis':>10}{'runs':>8}   verdict")
    for icc in (0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, ICC_CRIT,
                0.35, 0.50, 1.0):
        pl = "infini" if icc == 0 else f"{K/icc:.0f}"
        m = m_requis(icc)
        if m is None:
            print(f"{icc:>7.3f}{pl:>10}{'-':>10}{'-':>8}   IMPOSSIBLE a tout m")
        else:
            print(f"{icc:>7.3f}{pl:>10}{m:>10}{m*K:>8}   atteignable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
