"""Puissance avec la QUESTION comme unité statistique.

Le calcul précédent (n = 166 par bras) supposait 166 observations
INDÉPENDANTES. Or le banc produit n = passes × 30 questions, et les passes
d'une même question ne sont pas indépendantes.

Ce module répond à la question qui compte : **répéter les mêmes 30 questions
peut-il atteindre la puissance visée ?**
"""
from __future__ import annotations

import math

from scipy.stats import norm

P0 = 7 / 30
ALPHA, POWER = 0.05, 0.80
K_QUESTIONS = 30


def n_independant(p1: float, p2: float) -> int:
    z_a, z_b = norm.ppf(1 - ALPHA / 2), norm.ppf(POWER)
    pbar = (p1 + p2) / 2
    num = (z_a * math.sqrt(2 * pbar * (1 - pbar))
           + z_b * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2
    return math.ceil(num / (p1 - p2) ** 2)


N_REQ = n_independant(P0, P0 * 0.5)

print("=" * 76)
print("PUISSANCE — unite statistique : la QUESTION, pas le run")
print("=" * 76)
print(f"\nTaux de base D0 (grille B) : {P0:.3f}")
print(f"Cible : reduction RELATIVE de 50 %, alpha = {ALPHA}, puissance = {POWER}")
print(f"\nObservations INDEPENDANTES necessaires : n = {N_REQ} par bras")
print(f"Le banc dispose de K = {K_QUESTIONS} questions.")

print("\n--- Effet du regroupement : n effectif = n / [1 + (m-1)*ICC] ---")
print(f"\n{'ICC':>6}{'m=1':>8}{'m=11':>8}{'m=20':>8}{'m=50':>8}{'m -> inf':>11}"
      f"   atteint n={N_REQ} ?")
for icc in (0.0, 0.05, 0.10, 0.18, 0.25, 0.50, 0.75, 1.00):
    cells = []
    for m in (1, 11, 20, 50):
        deff = 1 + (m - 1) * icc
        cells.append(K_QUESTIONS * m / deff)
    plafond = K_QUESTIONS / icc if icc > 0 else float("inf")
    pl = "infini" if plafond == float("inf") else f"{plafond:.0f}"
    ok = "OUI" if plafond >= N_REQ else "NON — JAMAIS"
    print(f"{icc:>6.2f}" + "".join(f"{c:>8.0f}" for c in cells)
          + f"{pl:>11}   {ok}")

icc_crit = K_QUESTIONS / N_REQ
print(f"\n--- LE SEUIL QUI DECIDE ---")
print(f"  Quand m -> infini, n_effectif plafonne a K/ICC = {K_QUESTIONS}/ICC.")
print(f"  Ce plafond atteint {N_REQ} seulement si ICC <= {icc_crit:.3f}.")
print(f"\n  => Si ICC > {icc_crit:.3f}, AUCUN nombre de repetitions des memes")
print(f"     {K_QUESTIONS} questions n'atteint la puissance visee. Il faut PLUS DE")
print("     QUESTIONS, pas plus de passes.")

print("\n--- Nombre de QUESTIONS necessaires, selon l'ICC ---")
print(f"  (a m = 11 passes, pour obtenir n_effectif = {N_REQ})")
print(f"\n{'ICC':>6}{'questions requises':>22}{'runs totaux':>14}")
for icc in (0.0, 0.10, 0.25, 0.50, 0.75, 1.00):
    deff = 1 + (11 - 1) * icc
    k_req = math.ceil(N_REQ * deff / 11)
    print(f"{icc:>6.2f}{k_req:>22}{k_req*11:>14}")
print("\n  A ICC = 1 (une question est entierement determinee), il faut")
print(f"  {N_REQ} questions — et les repetitions n'apportent plus RIEN.")

print("\n--- Ce que le run confirmatoire a 330 runs peut donc livrer ---")
print("  330 runs = 30 questions x 11 passes.")
print("  Son n EFFECTIF se situe entre 30 (ICC = 1) et 330 (ICC = 0).")
print(f"  Il ne sera superieur a {N_REQ} que si ICC < {icc_crit:.3f} environ.")
print("  => L'ICC MESURE decide si ce run confirme quoi que ce soit.")
print("     Il est mesure par eval/clustered_grid.py sur les donnees collectees,")
print("     et non suppose.")
