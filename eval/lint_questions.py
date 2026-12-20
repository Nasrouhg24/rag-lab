"""Contrôle des pièges de correspondance sur le jeu de questions.

Tout jeton court accepté sans `case_sensitive` est un « Au » en puissance : une
recherche insensible à la casse ferait passer un mot courant de la langue pour
la réponse attendue. Ce module refuse de laisser passer ce cas en silence.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent

# Mots courants des deux langues : le prompt système est en français, le corpus
# et les questions sont en anglais, donc les deux peuvent apparaître en reponse.
MOTS = {
    "au", "or", "an", "and", "le", "la", "les", "de", "du", "des", "un", "une",
    "en", "ne", "on", "no", "so", "si", "ce", "se", "me", "te", "ya", "as",
    "at", "be", "by", "do", "he", "if", "in", "is", "it", "of", "to", "we",
    "the", "est", "ses", "sa", "son", "par", "pour", "sur", "que", "qui",
    "mais", "dans", "dur", "ble", "blé", "vin", "peau", "six", "sept", "huit",
}


# Alertes ARBITREES, conservees sciemment. L'appariement est `\b` + forme + `\b`
# (voir quality.py), ce qui ecarte la plupart des collisions de sous-chaine :
# « 0 C » ne peut pas apparier « 10 C », le `\b` echouant apres le « 1 ».
# Toute alerte HORS de cette liste fait echouer le controle.
# Les questions d'ORIGINE sont figees : les corriger changerait retroactivement
# la colonne de qualite des grilles A et B, deja mesurees et rapportees.
ORIGINE = {
    "Which river flows through Cairo?",
    "What is the currency of Japan?",
    "How many continents are there on Earth?",
    "What gas do plants absorb from the atmosphere?",
}

REVUES = {
    # --- les 30 d'ORIGINE : FIGEES, non modifiables. Signalees, pas corrigees.
    ("Which river flows through Cairo?", "Nil"),
    ("What is the currency of Japan?", "yen"),
    ("How many continents are there on Earth?", "sept"),
    ("How many continents are there on Earth?", "7"),
    ("What gas do plants absorb from the atmosphere?", "CO2"),
    # --- les 140 NOUVELLES, arbitrees une a une
    ("What is the longest river in Africa?", "Nil"),
    ("How many planets are there in the solar system?", "huit"),
    ("What is the atomic number of carbon?", "six"),
    # `Z=6` : 3 caracteres mais NON purement numerique, donc hors du refus de
    # principe. Distinctif, aucune collision plausible en prose.
    ("What is the atomic number of carbon?", "Z=6"),
    ("Which alcoholic drink is made from fermented grapes?", "vin"),
    ("What is the freezing point of water at sea level in degrees Celsius?",
     "0 C"),
    ("Which grain is traditionally used to make couscous?", "ble"),
    ("Which grain is traditionally used to make couscous?", "blé"),
    ("What is the second highest mountain in the world?", "K2"),
    ("What is the largest organ of the human body?", "peau"),
}


def main(path: str = "answers_control_170.jsonl") -> int:
    recs = [json.loads(l) for l in
            (ROOT / path).read_text(encoding="utf-8").splitlines() if l.strip()]
    print(f"{len(recs)} enregistrements")

    alertes = []
    for r in recs:
        cs = bool(r.get("case_sensitive"))
        for a in r["accept"]:
            t = a.strip()
            if cs:
                continue
            if len(t) <= 3 or t.lower() in MOTS:
                alertes.append((r["question"], t, len(t)))

    # CHIFFRE NU : refus de principe, pas sur liste. `\b7\b` apparie une date,
    # un indice de boucle ou une sortie d'outil. Une forme purement numerique de
    # 1 a 3 caracteres doit porter un mot ou une unite. Exempte : les questions
    # d'ORIGINE, figees, dont la correction changerait retroactivement les
    # grilles A et B.
    nus = [(q, t, n) for q, t, n in alertes
           if re.fullmatch(r"\d{1,3}", t) and q not in ORIGINE]
    for q, t, _ in nus:
        print(f"  CHIFFRE NU REFUSE  accept={t!r}  <-  {q[:52]}")

    nouvelles = [x for x in alertes if (x[0], x[1]) not in REVUES]
    for q, t, n in alertes:
        etat = "NON REVUE" if (q, t) not in REVUES else "revue    "
        print(f"  {etat}  accept={t!r} (len {n})  <-  {q[:52]}")
    print(f"alertes : {len(alertes)} dont NON REVUES : {len(nouvelles)}")

    # Informatif : une reponse qui est aussi un mot de SA PROPRE question peut
    # etre « trouvee » dans un echo de la question par le modele.
    echos = 0
    for r in recs:
        mots = {w.lower() for w in re.findall(r"[A-Za-z\u00c0-\u00ff0-9]+",
                                              r["question"])}
        for a in r["accept"]:
            if a.lower() in mots:
                echos += 1
                print(f"  ECHO    accept={a!r} figure dans sa question : "
                      f"{r['question'][:52]}")
    print(f"echos question/reponse : {echos}")

    doublons = {}
    for r in recs:
        doublons[r["question"]] = doublons.get(r["question"], 0) + 1
    dup = [q for q, n in doublons.items() if n > 1]
    print(f"doublons de question : {len(dup)}")

    if nus or nouvelles or echos or dup:
        print("CONTROLE EN ECHEC")
        return 1
    print("CONTROLE OK — aucun chiffre nu, aucune alerte non revue, aucun echo, aucun doublon")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:]))
