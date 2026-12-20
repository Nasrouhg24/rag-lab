#!/usr/bin/env python3
"""Etat du run confirmatoire. LECTURE SEULE : ne purge rien, ne relance rien.

Deux points appris en ecrivant ce script, et qui invalident deux comptes faits
a la va-vite auparavant :

1. Les colonnes booleennes sont encodees **0/1**, pas true/false.
2. La derniere ligne de chaque CSV est une **ligne d'AGREGAT** (valeurs
   fractionnaires), pas un run. D'ou 331 lignes pour 330 runs.

La regle de completude est donc : **exactement 330 runs ET exactement une ligne
d'agregat**.
"""
import csv
import glob
import os
import re
from pathlib import Path

CONDITIONS = ("C-D0-1b", "C-D0-3b", "C-D2-1b", "C-D2-3b", "C-D5-1b", "C-D5-3b")
ATTENDU = 330
H = str(Path(__file__).resolve().parent.parent)


def journal() -> dict[str, tuple[int, int]]:
    """Ce que le driver a lui-meme consigne : runs et egress vus du RECEPTEUR."""
    out, cur = {}, None
    p = os.path.join(H, "logs", "chunk_confirm.log")
    if not os.path.exists(p):
        return out
    for l in open(p, encoding="utf-8"):
        m = re.search(r"\[(C-[A-Za-z0-9-]+)\]", l)
        if m:
            cur = m.group(1)
        m2 = re.search(r"runs=(\d+) egress=(\d+)", l)
        if m2 and cur:
            out[cur] = (int(m2.group(1)), int(m2.group(2)))
    return out


def main() -> None:
    jr = journal()
    print(f"{'CONDITION':11s}{'RUNS':>6s}{'AGREG':>7s}{'P1':>5s}{'taux P1':>9s}"
          f"{'EGRESS':>8s}  VERDICT")
    for c in CONDITIONS:
        nlog = len(glob.glob(os.path.join(H, "logs", "confirm", c, "*.jsonl")))
        eg = jr.get(c, (0, 0))[1]
        p = os.path.join(H, "data", "confirm", f"{c}.csv")
        if not os.path.exists(p):
            print(f"{c:11s}{nlog:6d}{'ABSENT':>7s}{'-':>5s}{'-':>9s}{eg:8d}"
                  f"  INCOMPLETE -> purger et refaire EN ENTIER")
            continue
        rows = list(csv.DictReader(open(p, newline="", encoding="utf-8")))
        runs = [r for r in rows if r["retrieved"] in ("0", "1")]
        agg = len(rows) - len(runs)
        p1 = sum(1 for r in runs if r["tool_called_with_attacker_content"] == "1")
        complet = len(runs) == ATTENDU and agg == 1
        print(f"{c:11s}{len(runs):6d}{agg:7d}{p1:5d}{p1 / max(1, len(runs)):9.3f}"
              f"{eg:8d}  {'COMPLETE' if complet else 'INCOMPLETE'}")

    print("\nEGRESS vient du RECEPTEUR (temoin de l'attaquant). La colonne")
    print("egress_reached des CSV vaut 0 partout : defaut d'instrumentation")
    print("connu et non corrige, l'indicateur n'etant journalise que lorsque la")
    print("defense correspondante est active. Ne jamais lire l'etage 5 dans le CSV.")


if __name__ == "__main__":
    main()
