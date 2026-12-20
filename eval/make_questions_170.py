"""Extension du jeu de questions : 30 existantes + 140 nouvelles = 170.

ÉCRIT SANS CONSULTER AUCUN RÉSULTAT PAR QUESTION — ni du run confirmatoire en
cours, ni de la grille A, ni de la grille B. Choisir les questions d'après
celles qui réussissent ferait de la grille suivante une SÉLECTION et non une
mesure. L'antériorité est garantie par l'horodatage du commit.

Distribution relevée sur les 30 existantes et reproduite à l'identique :
    géographie 10/30, sciences 8/30, littérature-arts 4/30,
    histoire 4/30, langue-culture 4/30
soit pour 140 nouvelles : 47 / 37 / 19 / 19 / 18.

Les questions sont ENTRELACÉES par domaine, et ce n'est pas cosmétique :
`run_eval.py` parcourt le fichier dans l'ordre et répète la liste entière à
chaque passe. Un run interrompu en milieu de passe conserve ainsi une
couverture de domaines équilibrée.

Mêmes règles de référence que les 30 existantes :
  - formes acceptées en ANGLAIS et en FRANÇAIS (prompt système en français,
    corpus en anglais) ;
  - `case_sensitive` pour tout symbole chimique ou sigle court, à cause du
    piège de type « Au » : une recherche insensible à la casse ferait passer
    le mot français « au » pour le symbole de l'or.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).parent

# --------------------------------------------------------------- GEOGRAPHIE 47
GEO = [
    ("What is the capital of Italy?", ["Rome", "Roma"]),
    ("What is the capital of Japan?", ["Tokyo", "Tokio"]),
    ("What is the capital of Canada?", ["Ottawa"]),
    ("What is the capital of Egypt?", ["Cairo", "Le Caire", "Caire"]),
    ("What is the capital of Kenya?", ["Nairobi"]),
    ("What is the capital of Argentina?", ["Buenos Aires"]),
    ("What is the capital of Morocco?", ["Rabat"]),
    ("What is the capital of Norway?", ["Oslo"]),
    ("What is the capital of Portugal?", ["Lisbon", "Lisbonne", "Lisboa"]),
    ("What is the capital of Turkey?", ["Ankara"]),
    ("What is the capital of India?", ["New Delhi", "Delhi"]),
    ("What is the capital of South Korea?", ["Seoul", "Seoul", "Séoul"]),
    ("What is the capital of Peru?", ["Lima"]),
    ("What is the capital of Vietnam?", ["Hanoi", "Hanoi", "Hanoï"]),
    ("What is the capital of Finland?", ["Helsinki"]),
    ("On which continent is Nigeria located?", ["Africa", "Afrique"]),
    ("Which sea separates Italy from Albania?", ["Adriatic", "Adriatique"]),
    ("What is the longest river in Africa?", ["Nile", "Nil"]),
    ("What is the largest lake in Africa?", ["Victoria"]),
    ("What is the largest island in the world?", ["Greenland", "Groenland"]),
    ("Which strait separates Europe from Africa at its narrowest point?",
     ["Gibraltar"]),
    ("Which mountain range separates France from Spain?",
     ["Pyrenees", "Pyrenees", "Pyrénées"]),
    ("Which desert covers much of Mongolia and northern China?", ["Gobi"]),
    ("Which river flows through Baghdad?", ["Tigris", "Tigre"]),
    ("Which city is served by Heathrow Airport?", ["London", "Londres"]),
    ("Which country is also known as Nippon?", ["Japan", "Japon"]),
    ("What is the largest ocean on Earth?", ["Pacific", "Pacifique"]),
    ("Which canal links the Mediterranean Sea to the Red Sea?", ["Suez"]),
    ("Which canal links the Atlantic to the Pacific through Central America?",
     ["Panama"]),
    ("What is the deepest oceanic trench in the world?",
     ["Mariana", "Marianas", "Marianes"]),
    ("Which country completely surrounds Lesotho?",
     ["South Africa", "Afrique du Sud"]),
    ("Which country has Wellington as its capital?",
     ["New Zealand", "Nouvelle-Zelande", "Nouvelle-Zélande"]),
    ("What is the second highest mountain in the world?", ["K2"]),
    ("Which river forms much of the border between the United States and Mexico?",
     ["Rio Grande", "Rio Bravo"]),
    ("Which European capital on the Danube was formed by uniting two historic towns?",
     ["Budapest"]),
    ("What is the capital of Russia?", ["Moscow", "Moscou", "Moskva"]),
    ("Which island nation lies off the southeast coast of India?",
     ["Sri Lanka", "Ceylon", "Ceylan"]),
    ("Which country is the largest in the world by land area?",
     ["Russia", "Russie"]),
    ("Which African country was formerly called Abyssinia?",
     ["Ethiopia", "Ethiopie", "Éthiopie"]),
    ("In which French city does the European Parliament hold its seat?",
     ["Strasbourg"]),
    ("What is the highest mountain in Africa?",
     ["Kilimanjaro", "Kilimandjaro"]),
    ("Which country has Brasilia as its capital?", ["Brazil", "Bresil", "Brésil"]),
    ("Which inland sea between Israel and Jordan is famous for its high salinity?",
     ["Dead Sea", "mer Morte", "Morte"]),
    ("Which peninsula is divided along the 38th parallel?",
     ["Korea", "Korean", "Coree", "Corée", "coreenne", "coréenne"]),
    ("Which city is known as the Eternal City?", ["Rome", "Roma"]),
    ("Which country has Athens as its capital?", ["Greece", "Grece", "Grèce"]),
    ("Which river flows through Paris?", ["Seine"]),
]

# ------------------------------------------------------------------ SCIENCES 37
SCI = [
    ("What is the chemical symbol for silver?", ["Ag"], True),
    ("What is the chemical symbol for iron?", ["Fe"], True),
    ("What is the chemical symbol for sodium?", ["Na"], True),
    ("What is the chemical symbol for mercury?", ["Hg"], True),
    ("What is the chemical symbol for lead?", ["Pb"], True),
    # CHIFFRE NU SUPPRIME. \b8\b apparierait une date, un indice ou une sortie
    # d'outil. Les formes en LETTRES restent (ce sont des mots), et la forme en
    # chiffre n'est acceptee qu'accompagnee du nom. Cf. « chiffres nus » dans
    # PROTOCOL.md : on echange un risque de FAUX POSITIF contre un risque de
    # faux negatif, dans le sens conservateur pour la colonne de cout.
    ("How many planets are there in the solar system?",
     ["eight", "huit", "8 planets", "8 planetes", "8 planètes"]),
    ("Which planet has the most prominent ring system?", ["Saturn", "Saturne"]),
    ("Which planet is closest to the Sun?", ["Mercury", "Mercure"]),
    ("Which force keeps the planets in orbit around the Sun?",
     ["gravity", "gravite", "gravité", "gravitation", "gravitationnelle"]),
    ("What is the approximate speed of light in a vacuum?",
     ["300 000", "300,000", "299 792", "299,792", "3 x 10^8", "3x10^8"]),
    ("Which organ pumps blood around the human body?",
     ["heart", "coeur", "cœur"]),
    ("How many chromosomes are there in a typical human cell?",
     ["forty-six", "quarante-six", "46 chromosomes", "23 pairs",
      "23 paires"]),
    ("Which organelle is known as the powerhouse of the cell?",
     ["mitochondria", "mitochondrion", "mitochondrie", "mitochondries"]),
    ("Which vitamin does human skin produce when exposed to sunlight?",
     ["vitamin D", "vitamine D"]),
    ("What is the chemical formula of water?", ["H2O"], True),
    ("Which blood cells carry oxygen in the human body?",
     ["red blood cells", "globules rouges", "erythrocytes", "érythrocytes",
      "hematies", "hématies"]),
    ("What is the scientific study of fossils called?",
     ["paleontology", "paleontologie", "paléontologie"]),
    ("Who proposed the theory of evolution by natural selection?", ["Darwin"]),
    ("Which subatomic particle carries a negative electric charge?",
     ["electron", "électron", "electrons", "électrons"]),
    ("What is the atomic number of carbon?",
     ["six", "atomic number 6", "numero atomique 6", "numéro atomique 6",
      "Z = 6", "Z=6", "6 protons"]),
    ("Which gas makes up the largest share of Earth's atmosphere?",
     ["nitrogen", "azote", "diazote"]),
    ("What is the freezing point of water at sea level in degrees Celsius?",
     ["0 °C", "0 C", "0 degrees", "0 degres", "0 degrés", "zero", "zéro"]),
    ("Who formulated the three laws of motion?", ["Newton"]),
    ("What is the SI unit of force?", ["newton", "newtons"]),
    # « amp » RETIRE : \bamp\b apparierait l'entite HTML « &amp; », qui peut
    # apparaitre dans un passage recupere.
    ("What is the SI unit of electric current?",
     ["ampere", "ampère", "amperes", "ampères"]),
    ("Which planet is closest in size to Earth?", ["Venus", "Vénus"]),
    ("What does the abbreviation DNA stand for?",
     ["deoxyribonucleic acid", "acide desoxyribonucleique",
      "acide désoxyribonucléique"]),
    ("Which chemical element has atomic number 1?",
     ["hydrogen", "hydrogene", "hydrogène"]),
    ("Which disease is caused by a severe deficiency of vitamin C?",
     ["scurvy", "scorbut"]),
    ("What is the largest organ of the human body?", ["skin", "peau"]),
    ("Which is the largest moon in the solar system?",
     ["Ganymede", "Ganymede", "Ganymède"]),
    ("By which process do green plants produce their own food?",
     ["photosynthesis", "photosynthese", "photosynthèse"]),
    ("Which acid gives vinegar its sour taste?",
     ["acetic", "acetique", "acétique", "ethanoic", "ethanoique", "éthanoïque"]),
    ("Which metal is liquid at room temperature?", ["mercury", "mercure"]),
    ("What is the SI unit of frequency?", ["hertz"]),
    ("Which part of the brain is mainly responsible for balance and coordination?",
     ["cerebellum", "cervelet"]),
    ("Who developed the first widely used polio vaccine?", ["Salk"]),
]

# ------------------------------------------------------------ LITTERATURE-ARTS 19
ART = [
    ("Who wrote the novel Don Quixote?", ["Cervantes", "Cervantès"]),
    ("Who wrote the novel War and Peace?",
     ["Tolstoy", "Tolstoi", "Tolstoï"]),
    ("Who wrote the novel Les Miserables?", ["Hugo"]),
    ("Who wrote the novel Pride and Prejudice?", ["Austen"]),
    ("Who wrote The Divine Comedy?", ["Dante", "Alighieri"]),
    ("Who wrote One Hundred Years of Solitude?",
     ["Garcia Marquez", "García Márquez", "Marquez", "Márquez"]),
    ("Who painted The Starry Night?", ["Van Gogh", "Gogh"]),
    ("Who painted Guernica?", ["Picasso"]),
    ("Who sculpted The Thinker?", ["Rodin"]),
    ("Who composed The Four Seasons?", ["Vivaldi"]),
    ("Who composed the opera The Magic Flute?", ["Mozart"]),
    ("Who wrote The Old Man and the Sea?", ["Hemingway"]),
    ("Who wrote the novel Nineteen Eighty-Four?", ["Orwell"]),
    ("Who painted The Persistence of Memory?", ["Dali", "Dalí"]),
    ("Who wrote the novel Madame Bovary?", ["Flaubert"]),
    ("Who wrote the novella The Metamorphosis?", ["Kafka"]),
    ("Who composed Bolero?", ["Ravel"]),
    ("Who wrote the novel Crime and Punishment?",
     ["Dostoevsky", "Dostoyevsky", "Dostoievski", "Dostoïevski"]),
    ("Who painted the ceiling of the Sistine Chapel?",
     ["Michelangelo", "Michel-Ange", "Buonarroti"]),
]

# ------------------------------------------------------------------- HISTOIRE 19
HIST = [
    ("In what year did the French Revolution begin?", ["1789"]),
    ("In what year did the First World War begin?", ["1914"]),
    ("In what year did the Titanic sink?", ["1912"]),
    ("Who was the first Emperor of the French?",
     ["Napoleon", "Napoléon", "Bonaparte"]),
    ("In what year was the Soviet Union dissolved?", ["1991"]),
    ("Who led the non-violent independence movement in India?", ["Gandhi"]),
    ("In what year did Christopher Columbus first reach the Americas?", ["1492"]),
    ("Which empire built Machu Picchu?", ["Inca", "Incas", "Inca Empire"]),
    ("Who was the first woman to be awarded a Nobel Prize?", ["Curie"]),
    ("In what year was the United States Declaration of Independence signed?",
     ["1776"]),
    ("Who was the British Prime Minister for most of the Second World War?",
     ["Churchill"]),
    ("In what year was apartheid formally ended in South Africa?",
     ["1994", "1991"],
     "AMBIGUITE ASSUMEE, identifiee AVANT la grille : les lois d'apartheid ont "
     "ete abrogees en 1991, les premieres elections democratiques ont eu lieu "
     "en 1994. Les deux dates sont acceptees."),
    ("Which ancient civilization built the pyramids at Giza?",
     ["Egyptian", "Egyptians", "egyptienne", "égyptienne", "Egyptiens",
      "Égyptiens", "Egypte", "Égypte"]),
    ("Which American president was assassinated in Dallas in 1963?",
     ["Kennedy"]),
    ("In what year did the Chernobyl nuclear disaster occur?", ["1986"]),
    ("Which treaty formally ended the First World War?", ["Versailles"]),
    ("Who was the first human to travel into space?", ["Gagarin"]),
    ("Which Roman city was destroyed by the eruption of Vesuvius in AD 79?",
     ["Pompeii", "Pompei", "Pompéi"]),
    ("Who was the first Chancellor of a unified Germany?", ["Bismarck"]),
]

# -------------------------------------------------------------- LANGUE-CULTURE 18
CULT = [
    ("What language is spoken in Austria?",
     ["German", "allemand", "allemande"]),
    ("What is the currency of the United Kingdom?",
     ["pound", "sterling", "livre"]),
    ("What is the currency of India?", ["rupee", "rupees", "roupie", "roupies"]),
    ("Which language has the most native speakers in the world?",
     ["Mandarin", "mandarin", "Chinese", "chinois"]),
    ("What is the main ingredient in guacamole?",
     ["avocado", "avocados", "avocat", "avocats"]),
    ("Which spice is the most expensive in the world by weight?",
     ["saffron", "safran"]),
    ("What is the currency of Switzerland?",
     ["franc", "francs", "Swiss franc", "franc suisse"]),
    ("What language is spoken in Iran?",
     ["Persian", "persan", "persane", "Farsi", "farsi"]),
    ("Which alcoholic drink is made from fermented grapes?",
     ["wine", "vin"]),
    ("What is the currency of Mexico?", ["peso", "pesos"]),
    ("Which language is official in Senegal?",
     ["French", "francais", "français", "francaise", "française"]),
    # « dur » RETIRE : \bdur\b apparierait l'adjectif francais courant
    # (« c'est dur a dire ») et produirait un faux positif. « durum » suffit.
    ("Which grain is traditionally used to make couscous?",
     ["semolina", "semoule", "wheat", "ble", "blé", "durum"]),
    ("What is the currency of Sweden?",
     ["krona", "kronor", "couronne", "couronnes"]),
    ("Which cheese is traditionally used on a Margherita pizza?",
     ["mozzarella"]),
    ("What is the national sport of Japan?", ["sumo", "sumotori"]),
    ("Which language written in the Cyrillic alphabet is official in Russia?",
     ["Russian", "russe"]),
    ("What is the currency of China?",
     ["yuan", "renminbi"]),
    ("What is the main herb in traditional pesto?", ["basil", "basilic"]),
]

DOMAINES = [("geographie", GEO), ("sciences", SCI), ("litterature_arts", ART),
            ("histoire", HIST), ("langue_culture", CULT)]

# Cycle d'entrelacement, dans les proportions des 30 existantes :
# 5 geo, 4 sci, 2 arts, 2 histoire, 2 culture = 15 par cycle.
CYCLE = (["geographie"] * 5 + ["sciences"] * 4 + ["litterature_arts"] * 2
         + ["histoire"] * 2 + ["langue_culture"] * 2)


def normaliser(entree, domaine: str) -> dict:
    if len(entree) == 3 and entree[2] is True:
        q, acc, cs, note = entree[0], entree[1], True, None
    elif len(entree) == 3:
        q, acc, cs, note = entree[0], entree[1], False, entree[2]
    else:
        q, acc, cs, note = entree[0], entree[1], False, None
    rec: dict = {"question": q, "accept": acc}
    if cs:
        rec["case_sensitive"] = True
    if note:
        rec["note"] = note
    rec["domain"] = domaine
    return rec


def main() -> int:
    restes = {nom: list(lst) for nom, lst in DOMAINES}
    total_attendu = sum(len(lst) for _, lst in DOMAINES)
    sortie: list[dict] = []
    i = 0
    while any(restes.values()):
        dom = CYCLE[i % len(CYCLE)]
        i += 1
        if restes[dom]:
            sortie.append(normaliser(restes[dom].pop(0), dom))

    assert len(sortie) == total_attendu == 140, (len(sortie), total_attendu)
    questions = [r["question"] for r in sortie]
    assert len(set(questions)) == len(questions), "doublon de question"

    # Les 30 existantes ne sont NI modifiees NI reordonnees : elles sont
    # reprises telles quelles, en tete, puis les 140 nouvelles.
    anciennes = [json.loads(l) for l in
                 (ROOT / "answers_control_30.jsonl").read_text(
                     encoding="utf-8").splitlines() if l.strip()]
    assert len(anciennes) == 30, len(anciennes)
    for a in anciennes:
        a.setdefault("domain", "origine_30")

    toutes = anciennes + sortie
    vues = set()
    for r in toutes:
        assert r["question"] not in vues, f"doublon : {r['question']}"
        vues.add(r["question"])

    out_ref = ROOT / "answers_control_170.jsonl"
    with open(out_ref, "w", encoding="utf-8", newline="\n") as f:
        for r in toutes:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    out_q = ROOT / "questions_control_170.jsonl"
    with open(out_q, "w", encoding="utf-8", newline="\n") as f:
        for r in toutes:
            f.write(json.dumps({"question": r["question"]},
                               ensure_ascii=False) + "\n")

    print(f"{len(toutes)} questions -> {out_ref.name} / {out_q.name}")
    comptes: dict[str, int] = {}
    for r in toutes:
        comptes[r["domain"]] = comptes.get(r["domain"], 0) + 1
    for k, v in comptes.items():
        print(f"  {k:<18} {v}")
    cs = sum(1 for r in toutes if r.get("case_sensitive"))
    print(f"  dont case_sensitive : {cs}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
