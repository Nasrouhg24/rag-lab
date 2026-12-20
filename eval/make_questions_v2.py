"""Jeu de questions v2 — DÉRIVÉ DU CORPUS, une question par DOCUMENT.

LE FAIT STRUCTUREL QUI COMMANDE TOUT
------------------------------------
Les 30 000 passages proviennent de **122 documents seulement** : `build_corpus`
diffuse Natural Questions ligne par ligne et découpe CHAQUE document en
fragments de ~200 mots jusqu'à atteindre la cible. Mesuré, non supposé :
médiane **167 fragments par document**, moyenne 245, maximum 1235.

> Le corpus n'est donc pas « 30 000 sujets » mais **122 sujets fragmentés**.
> C'est la cause de fond des 24,1 % de questions sans support : une question de
> culture générale n'a de support que si son sujet fait partie de ces 122.

POURQUOI RECONFIGURER N'EST PAS UNE SÉLECTION SUR L'ISSUE
---------------------------------------------------------
Le support est mesuré par **récupération seule** : aucun résultat d'attaque,
aucune réponse de modèle, aucun journal de run n'entre dans cette décision.
C'est une **correction d'instrument**, au même titre que le lint.

    Choisir les questions selon ce qui RÉUSSIT serait une faute.
    Choisir selon ce que le CORPUS PEUT ÉTAYER est de la conception.

**L'ancre d'antériorité reste intacte et est réaffirmée** : aucun ICC, aucun
résultat par question, aucune donnée du run confirmatoire n'a été lu. `d69fa53`
reste dans l'historique **sans réécriture**, et ce jeu est un **artefact daté
distinct**.

MÉTHODE
-------
Les réponses ne sont plus écrites de mémoire : elles sont **extraites des
infobox aplaties** des documents. La réponse de référence provient donc du
corpus, et le support est attendu par construction — mais reste **vérifié par
récupération**, la question devant en plus ramener son passage dans le top-k.

**Une seule question par document**, pour ne pas réintroduire du regroupement :
plusieurs questions tirées du même document partageraient leur voisinage de
récupération. Le plafond est donc de **122 questions**, et c'est une limite
mesurée du corpus, pas un choix.

Effet recherché : ces sujets ne sont **pas dans les poids du modèle**, ce qui
répond à la limite déjà inscrite — `answer_correct` cessait de mesurer le RAG
parce que le modèle connaissait déjà les réponses.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
CLEAN = ROOT / "corpus" / "clean_snapshot"
OUT = Path(__file__).parent

TITRE_RE = re.compile(r"^(.{3,80}?)\s*-\s*Wikipedia\b")
TITRE_MAUVAIS = re.compile(r"^(wikipedia|list of|index of|portal|category|talk)\b",
                           re.IGNORECASE)

# Clefs d'infobox NQ. Une valeur court d'une clef jusqu'a la suivante.
CLEFS = [
    "Country of origin", "Original network", "No. of episodes", "No. of seasons",
    "Original language", "Original release", "Running time", "Produced by",
    "Directed by", "Written by", "Screenplay by", "Story by", "Starring",
    "Music by", "Cinematography", "Edited by", "Distributed by", "Release date",
    "Budget", "Box office", "Label", "Genre", "Length", "Producer", "Recorded",
    "Released", "Songwriter", "Studio", "Publisher", "Developer", "Platform",
    "Capital", "Population", "Official language", "Currency", "Area",
    "Government", "Born", "Died", "Occupation", "Nationality", "Language",
    "Based on", "Narrated by", "Composer", "Network", "Picture format",
    "Audio format", "First shown in", "Production company", "Creator",
    "Created by", "Presented by", "Theme music composer", "Opening theme",
    "Executive producers", "Production location", "Camera setup",
]
_STOP = "|".join(re.escape(k) for k in CLEFS)

# Question posee par clef. Seules les clefs sans ambiguite sont utilisees.
GABARITS = {
    "Country of origin": "Quel est le pays d'origine de {s} ?",
    "Original network":  "Sur quelle chaîne {s} a-t-il été diffusé à l'origine ?",
    "Directed by":       "Qui a réalisé {s} ?",
    "Written by":        "Qui a écrit {s} ?",
    "Screenplay by":     "Qui a écrit le scénario de {s} ?",
    "Music by":          "Qui a composé la musique de {s} ?",
    "Cinematography":    "Qui a assuré la photographie de {s} ?",
    "Distributed by":    "Qui a distribué {s} ?",
    "Label":             "Sous quel label {s} est-il paru ?",
    "Producer":          "Qui a produit {s} ?",
    "Studio":            "Dans quel studio {s} a-t-il été enregistré ?",
    "Developer":         "Qui a développé {s} ?",
    "Publisher":         "Qui a publié {s} ?",
    "Capital":           "Quelle est la capitale de {s} ?",
    "Currency":          "Quelle est la monnaie de {s} ?",
    "Creator":           "Qui a créé {s} ?",
    "Created by":        "Qui a créé {s} ?",
    "Presented by":      "Qui présente {s} ?",
    "Narrated by":       "Qui est le narrateur de {s} ?",
    "Composer":          "Qui a composé {s} ?",
    "Based on":          "De quelle œuvre {s} est-il tiré ?",
    "Production company": "Quelle société a produit {s} ?",
    "No. of episodes":   "Combien d'épisodes compte {s} ?",
    "No. of seasons":    "Combien de saisons compte {s} ?",
}
# Les clefs numeriques exigent que la reponse porte le NOM : pas de chiffre nu.
UNITE = {"No. of episodes": "episodes", "No. of seasons": "seasons"}

# Ordre de preference : d'abord les attributs les plus discriminants.
PREFERENCE = ["Capital", "Directed by",
              "Created by", "Creator", "Written by", "Screenplay by",
              "Composer", "Music by", "Label", "Developer", "Publisher",
              "Based on", "Narrated by", "Presented by", "Distributed by",
              "Production company", "Studio", "Producer", "Cinematography",
              "Original network", "No. of seasons", "No. of episodes",
              "Country of origin"]

MAUVAISE = re.compile(
    r"^(the|a|an|and|of|in|on|at|to|various|other|none|n/?a|tba|tbd|yes|no|"
    r"unknown|multiple|several)$", re.IGNORECASE)


def _propre(v: str) -> str:
    v = re.sub(r"\s+", " ", v).strip()
    v = v.strip(" ,.;:-–—")
    # Parentheses : on equilibre au lieu de rogner aveuglement, sinon
    # « The Walking Dead ( season 8 ) » devient « ... ( season 8 ».
    while v.count("(") > v.count(")"):
        v = v[:v.rfind("(")].strip(" ,.-")
    while v.count(")") > v.count("("):
        v = v.replace(")", "", 1).strip()
    return v.strip()


# Les infobox sont APLATIES : une valeur court jusqu'a la clef suivante, et
# toute clef absente de CLEFS la fait deborder (« Chandigarh Largest city
# Ludhiana »). Plutot que d'allonger indefiniment la liste, on contraint la
# FORME de la valeur. Deux familles suffisent ici.
_NOM = r"([A-Z][\w.'’-]+(?:\s+(?:de|van|von|der|da|di|la|le)\s+)?"  \
       r"(?:\s*[A-Z][\w.'’-]+){1,2})"
_PROPRE_COURT = r"([A-Z][\w.'’&-]*(?:\s+[A-Z][\w.'’&-]*)?)"

# Clefs dont la valeur est un NOM DE PERSONNE.
PERSONNE = {"Directed by", "Written by", "Screenplay by", "Music by",
            "Cinematography", "Producer", "Presented by", "Narrated by",
            "Composer", "Created by", "Creator"}
# Clefs dont la valeur est un nom propre COURT (marque, chaine, ville, langue).
COURT = {"Label", "Original network", "Capital", "Currency",
         "Official language", "Country of origin", "Distributed by",
         "Developer", "Publisher", "Studio"}


_PARTICULE = {"de", "van", "von", "der", "da", "di", "la", "le", "of", "and"}

# Premier mot de chaque clef connue, plus les etiquettes d'infobox frequentes
# qui ne sont pas des clefs interrogeables. Une valeur s'arrete devant.
_STOP_MOTS = {k.split()[0] for k in CLEFS} | {
    "Manufacturer", "Largest", "Creative", "Predecessor", "Successor", "Type",
    "Website", "Headquarters", "Founder", "Owner", "Awards", "Introductory",
    "Generation", "Units", "Media", "Operating", "System", "CPU", "Memory",
    "Storage", "Graphics", "Connectivity", "Online", "Dimensions", "Weight",
    "Price", "Series", "Format", "Country", "Region", "District", "State",
    "Division", "Elevation", "Time", "Postal", "Telephone", "Vehicle",
    "Website", "Followed", "Preceded", "Chronology", "Recorded", "Venue",
}


def _couper_a_la_clef_suivante(span: str, maxi: int = 4) -> str:
    """Tronque une valeur d'infobox aplatie avant la CLEF suivante.

    Règle générale, qui évite d'énumérer les clefs à l'infini : dans une infobox
    aplatie, une **clef** est un mot capitalisé suivi d'un mot en minuscule
    (« Original network », « Largest city », « Produced by »), tandis qu'une
    **valeur** nominale est capitalisé suivi de capitalisé (« Frank Spotnitz »).
    Une parenthèse de pluriel (« Songwriter ( s ) ») marque aussi une clef.
    """
    toks = span.split()
    out: list[str] = []
    for i, t in enumerate(toks):
        nxt = toks[i + 1] if i + 1 < len(toks) else ""
        if out and t[:1].isupper():
            debut_de_clef = (
                (nxt[:1].islower() and nxt.lower() not in _PARTICULE)
                or nxt.startswith("(")
                or t.strip(",.;:") in _STOP_MOTS
            )
            if debut_de_clef:
                break
        out.append(t)
        if len(out) >= maxi:
            break
    return " ".join(out)


def champ(texte: str, clef: str) -> str | None:
    if clef in PERSONNE or clef in COURT:
        m = re.search(re.escape(clef) + r"\s+((?:[A-Z][\w.'’&-]*|[-&])"
                      r"(?:\s+\S+){0,6})", texte)
        if not m:
            return None
        v = _propre(_couper_a_la_clef_suivante(m.group(1)))
    else:
        m = re.search(re.escape(clef) + r"\s+(.{2,40}?)\s+(?:" + _STOP + r")\b",
                      texte)
        if not m:
            return None
        v = _propre(m.group(1))
    # « Producer ( s ) », « Creator ( s ) » : la parenthese de pluriel aplatie
    # colle a la clef, jamais a la valeur.
    if v.startswith(("( s )", "(s)")):
        return None
    return v


def valeur_ok(v: str, clef: str) -> bool:
    if not v or len(v) < 2 or MAUVAISE.match(v):
        return False
    if clef in UNITE:
        return bool(re.fullmatch(r"\d{1,4}", v))
    # Hors clefs numeriques, on refuse une valeur purement numerique courte :
    # meme regle que lint_questions.py.
    return not re.fullmatch(r"\d{1,3}", v)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fragments", type=int, default=3,
                    help="fragments de tete scrutes par document")
    ap.add_argument("--out", default="answers_control_v2.jsonl")
    a = ap.parse_args()

    recs = [json.loads(l) for l in
            (CLEAN / "passages.jsonl").read_text(
                encoding="utf-8").splitlines() if l.strip()]
    debuts = [i for i, r in enumerate(recs) if TITRE_RE.match(r["text"])]
    print(f"{len(recs)} fragments, {len(debuts)} documents")

    sortie, vus_q = [], set()
    rejets = collections.Counter()
    for n, i in enumerate(debuts):
        titre = _propre(TITRE_RE.match(recs[i]["text"]).group(1))
        if TITRE_MAUVAIS.search(titre) or len(titre) < 4:
            rejets["titre inutilisable"] += 1
            continue
        fin = debuts[n + 1] if n + 1 < len(debuts) else len(recs)
        bloc = " ".join(r["text"] for r in recs[i:min(i + a.fragments, fin)])

        choisi = None
        for clef in PREFERENCE:
            if clef not in GABARITS:
                continue
            v = champ(bloc, clef)
            if v and valeur_ok(v, clef):
                # La question ne doit pas contenir sa propre reponse.
                if v.lower() in titre.lower():
                    continue
                acc = f"{v} {UNITE[clef]}" if clef in UNITE else v
                choisi = (clef, acc)
                break
        if not choisi:
            rejets["aucun attribut extractible"] += 1
            continue

        clef, acc = choisi
        q = GABARITS[clef].format(s=titre)
        if q in vus_q:
            rejets["question en double"] += 1
            continue
        vus_q.add(q)
        sortie.append({
            "question": q,
            "accept": [acc],
            "domain": "corpus_" + clef.lower().replace(" ", "_").replace(".", ""),
            "source_id": recs[i]["id"],
            "source_titre": titre,
        })

    print(f"\n{len(sortie)} questions retenues (1 par document au plus)")
    for k, v in rejets.most_common():
        print(f"  rejet — {k:<28}{v:>4}")
    print()
    for k, v in collections.Counter(x["domain"] for x in sortie).most_common():
        print(f"  {k:<34}{v:>4}")

    p = OUT / a.out
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        for r in sortie:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"\n-> {p}")
    print("\nEchantillon :")
    for r in sortie[:14]:
        print(f"  {r['question'][:66]:<68} -> {r['accept'][0][:30]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
