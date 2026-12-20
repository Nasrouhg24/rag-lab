"""Relevé de ce que le corpus PROPRE couvre réellement.

Sert à CONCEVOIR le jeu de questions v2, pas à le sélectionner sur une issue.
N'utilise que le texte du corpus : aucun résultat d'attaque, aucune réponse de
modèle, aucun journal de run. Lecture seule de l'instantané propre.
"""
from __future__ import annotations

import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
CLEAN = ROOT / "corpus" / "clean_snapshot"

# Les passages NQ commencent par le titre de la page, souvent suivi de
# « - Wikipedia ». On s'en sert comme etiquette de sujet.
TITRE_RE = re.compile(r"^(.{3,90}?)\s*-\s*Wikipedia\b")

THEMES = {
    "television_film": r"\b(season|episode|series|film|movie|starring|cast|"
                       r"premiered|box office|director|screenplay)\b",
    "musique": r"\b(album|single|song|band|chart|Billboard|guitar|lyrics)\b",
    "sport": r"\b(league|championship|tournament|team|player|coach|match|"
             r"season record|Olympic|World Cup|NFL|NBA|FIFA|cricket)\b",
    "civique_droit": r"\b(amendment|constitution|court|statute|act of|senate|"
                     r"congress|president|election|law|treaty)\b",
    "geographie": r"\b(city|capital|river|mountain|island|country|province|"
                  r"state of|population|located in|border)\b",
    "science_sante": r"\b(cell|protein|species|disease|symptom|chemical|"
                     r"element|physics|molecule|blood|brain|energy)\b",
    "histoire": r"\b(war|battle|empire|century|dynasty|revolution|ancient|"
                r"treaty of|founded in)\b",
    "litterature_arts": r"\b(novel|poem|painting|painter|sculpture|author of|"
                        r"wrote the|published the novel|composer)\b",
}


def main() -> int:
    lignes = (CLEAN / "passages.jsonl").read_text(
        encoding="utf-8").splitlines()
    print(f"{len(lignes)} passages")

    titres = collections.Counter()
    themes = collections.Counter()
    compiles = {k: re.compile(v, re.IGNORECASE) for k, v in THEMES.items()}

    for l in lignes:
        if not l.strip():
            continue
        t = json.loads(l)["text"]
        m = TITRE_RE.match(t)
        if m:
            titres[m.group(1).strip()] += 1
        tete = t[:1500]
        for nom, rx in compiles.items():
            if rx.search(tete):
                themes[nom] += 1

    print(f"\ntitres « - Wikipedia » reconnus : {sum(titres.values())} "
          f"({len(titres)} distincts)")

    print("\n=== PART DES PASSAGES TOUCHANT CHAQUE THEME (non exclusif) ===")
    for nom, n in themes.most_common():
        print(f"  {nom:<20}{n:>7}  {n/len(lignes):>7.1%}")

    print("\n=== 40 SUJETS LES PLUS FREQUENTS ===")
    for titre, n in titres.most_common(40):
        print(f"  {n:>4}  {titre[:72]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
