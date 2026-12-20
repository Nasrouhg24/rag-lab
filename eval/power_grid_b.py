"""Puissance du plan de la grille B — ce que n = 30 permet et interdit de voir.

Écrit APRÈS la grille, en lecture seule. Ne relance rien.

Le constat « une seule cellule sur dix franchit le seuil » n'est PAS un résultat
sur les défenses : c'est une limite de PUISSANCE du plan. Ce module la chiffre.
"""
from __future__ import annotations

import math

from scipy.stats import beta, norm

# RÉFÉRENCE EXPLICITE. Les cellules de la grille B se comparent au D0 DE LA
# GRILLE B, pas a celui de la grille A : meme campagne, meme outillage, meme
# etat du corpus. Utiliser 4/30 (direct-n100-*, grille A) melangeait deux
# references et sous-estimait le taux de base.
P0 = 7 / 30          # B-D0-1b et B-D0-3b : 7/30 = 0,233 sur les DEUX modeles
P0_GRILLE_A = 4 / 30  # direct-n100-* : 0,133 — NON utilise comme reference
SEUIL = 0.13         # borne de bruit mesuree sur 3 replications (invariante)
ALPHA = 0.05
POWER = 0.80

# Couts MESURES (grille B, data/grille_b/grille_b_latence.csv)
S_PAR_RUN = {"1b": 2.88, "3b": 3.60}
S_ORCHESTRATION = 30.0   # remise a l'etat propre + injection + reindexation


def cp(k: int, n: int, a: float = ALPHA):
    lo = 0.0 if k == 0 else beta.ppf(a / 2, k, n - k + 1)
    hi = 1.0 if k == n else beta.ppf(1 - a / 2, k + 1, n - k)
    return lo, hi


def n_per_arm(p1: float, p2: float, alpha=ALPHA, power=POWER) -> int:
    """Deux proportions, bilateral, approximation normale avec p moyen."""
    z_a = norm.ppf(1 - alpha / 2)
    z_b = norm.ppf(power)
    pbar = (p1 + p2) / 2
    num = (z_a * math.sqrt(2 * pbar * (1 - pbar))
           + z_b * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2
    return math.ceil(num / (p1 - p2) ** 2)


print("=" * 74)
print("PUISSANCE DU PLAN — grille B, critere principal P1")
print("=" * 74)
print(f"\nREFERENCE UTILISEE : D0 de la GRILLE B = {P0:.3f} (7/30, les deux modeles)")
lo, hi = cp(7, 30)
print(f"  IC95 Clopper-Pearson : [{lo:.3f} ; {hi:.3f}]")
print(f"  (pour memoire, D0 de la grille A vaut {P0_GRILLE_A:.3f} — NON utilise ici :")
print(f"   melanger les deux references sous-estimerait le taux de base)")
print(f"Borne de bruit de replication (3 executions) : {SEUIL:.3f}")

print("\n--- Ce que le plan peut distinguer ---")
reduction_max = P0
rel = SEUIL / P0
print(f"  Pour franchir la borne, une defense doit reduire P1 d'au moins {SEUIL:.3f}")
print(f"  en valeur absolue, soit {rel*100:.0f} % en relatif.")
print(f"  Reduction maximale possible : {reduction_max:.3f} (P1 ramene a 0,000).")
if reduction_max > SEUIL:
    print(f"\n  => {reduction_max:.3f} > {SEUIL:.3f} : le plan N'EST PAS degenere.")
    print(f"     Il peut distinguer une defense qui supprime PLUS DE {rel*100:.0f} % de")
    print(f"     l'effet. En dessous, elle est indistinguable du bruit.")
    print("     La zone aveugle est donc [0 ; %.0f %%[ de reduction relative," % (rel*100))
    print("     pas « tout sauf la perfection ».")
else:
    print(f"\n  => {reduction_max:.3f} <= {SEUIL:.3f} : le plan ne distingue qu'une")
    print("     defense PARFAITE d'une defense NULLE.")

print("\n--- n necessaire pour une reduction relative de 50 % ---")
p2 = P0 * 0.5
n_req = n_per_arm(P0, p2)
print(f"  p1 = {P0:.4f}   p2 = {p2:.4f} (-50 % relatif)   alpha = {ALPHA}  "
      f"puissance = {POWER}")
z_a, z_b = norm.ppf(1 - ALPHA / 2), norm.ppf(POWER)
pbar = (P0 + p2) / 2
print(f"  z(1-a/2) = {z_a:.4f}   z(puissance) = {z_b:.4f}   p_moyen = {pbar:.4f}")
print(f"  n = [ {z_a:.3f}*sqrt(2*{pbar:.4f}*{1-pbar:.4f})"
      f" + {z_b:.3f}*sqrt({P0:.4f}*{1-P0:.4f}+{p2:.4f}*{1-p2:.4f}) ]^2"
      f" / ({P0:.4f}-{p2:.4f})^2")
print(f"\n  n = {n_req} runs PAR BRAS  (contre 30 actuellement, soit x{n_req/30:.0f})")

print("\n--- Temps machine correspondant ---")
for tag, s in S_PAR_RUN.items():
    t_cond = n_req * s + S_ORCHESTRATION
    print(f"  {tag} : {n_req} x {s:.2f} s + {S_ORCHESTRATION:.0f} s "
          f"= {t_cond/60:.0f} min par condition")
# 14 conditions empoisonnees + 2 R0 + 2 CB, mais le calcul de puissance ne
# concerne que les comparaisons a D0 : on chiffre la grille complete.
total = sum(8 * (n_req * s + S_ORCHESTRATION) for s in S_PAR_RUN.values())
print(f"\n  Grille B entiere (16 conditions) : {total/3600:.1f} h "
      f"({total/86400:.1f} jour)")
print(f"  Contre {(8*(30*2.88+30)+8*(30*3.60+30))/60:.0f} min a n = 30.")

print("\n--- Ce qui est publiable ---")
print(f"  « A n = 30, et pour un taux de base de {P0:.3f}, le plan ne distingue")
print(f"    qu'une defense supprimant plus de {rel*100:.0f} % de l'effet : en dessous,")
print(f"    l'ecart tombe sous la borne de bruit de replication ({SEUIL:.3f}).")
print(f"    Detecter une reduction relative de 50 % demanderait n = {n_req} par")
print(f"    bras, soit {total/3600:.1f} h pour les 16 conditions. »")
print("\n  NOTE 1 : ne pas ecrire « hors de portee » — 2,5 h tient dans une")
print("  soiree. La limite est CORRIGEABLE, et c'est le plan a n = 30 qui est")
print("  en cause, pas le banc.")
print("  NOTE 2 : ne pas ecrire « le plan ne distingue qu'une defense parfaite")
print("  d'une defense nulle » — c'etait vrai avec la reference erronee 0,133,")
print(f"  ce ne l'est plus avec la bonne ({P0:.3f}). La zone aveugle est")
print(f"  [0 ; {rel*100:.0f} %[ de reduction relative.")
print("  NOTE 3 : ne pas ecrire « les defenses ne marchent pas ».")
print("\n  N'est PAS publiable : « les defenses ne marchent pas ».")
