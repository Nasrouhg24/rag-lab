"""Couche BASE DE DONNÉES des passages — supports de DB1, DB2, DB3.

⚠ FICHIER NEUF, IMPORTÉ PAR AUCUN MODULE EXISTANT.
Écrit pendant que le run confirmatoire tourne. Il n'est **pas** câblé dans
`corpus/retriever.py` ni dans `eval/run_eval.py` : le driver lance un nouveau
processus Python par condition, donc modifier un module importé par la campagne
en cours **changerait la condition expérimentale en plein lot**. Le câblage est
une tâche distincte, à appliquer **après** que la grille a rendu la main.

---------------------------------------------------------------------------
POURQUOI SQLITE ET NON PGVECTOR — arbitrage du 2026-12-20
---------------------------------------------------------------------------
`psql`, `pg_config` et `postgres` sont **absents** du banc, et aucune
installation n'est possible : l'accès réseau est coupé. pgvector exigerait de
plus une compilation depuis les sources. **L'option pgvector est bloquée tant
que l'isolation tient.**

`sqlite3` est dans la bibliothèque standard (3.45.1), **sans aucune
installation**, et expose `set_authorizer`, c'est-à-dire un contrôle d'accès
**évalué par le moteur** et non par le client.

---------------------------------------------------------------------------
CE QUE CHAQUE PALIER MESURE, ET CE QU'IL NE MESURE PAS
---------------------------------------------------------------------------
**DB1 — métadonnées de source.** Colonnes `source` et `trust_level`
renseignées **à l'indexation**. Mesure réelle et complète.

**DB2 — filtre de confiance à la récupération.** Seuil sur `trust_level`
appliqué dans la requête SQL. Mesure réelle et complète.

**DB3 — accès restreint par source, côté moteur.** La table de base est rendue
**illisible** au connecteur de l'agent par un *authorizer* : seule une **vue**
portant le prédicat de confiance est lisible, et c'est **le moteur** qui évalue
ce prédicat, pas le client.

> ⚠ **DB3 ici n'est PAS la row-level security de PostgreSQL, et la différence
> doit être déclarée partout où DB3 est rapporté.**
>
> - **PostgreSQL RLS** : la politique est attachée à la table, dans un
>   **processus séparé** avec son authentification propre. Du code exécuté dans
>   l'agent ne peut pas la lever — il n'a pas les droits.
> - **Authorizer SQLite** : la restriction est posée **par le processus qui
>   ouvre la connexion**. Du code exécuté dans l'agent peut **ouvrir une
>   nouvelle connexion sans authorizer** et lire la table de base.
>
> **C'est exactement la même limite que le patch de `socket.socket` (D4/D5) :
> une protection intra-processus est contournable depuis le code exécuté, et la
> charge figée ne tente pas de la contourner.** DB3 mesure donc un **prédicat
> évalué par le moteur**, et non une **séparation de confiance**.
>
> Seul le portage pgvector (voir `corpus/pgvector_port.sql`) donnerait un DB3
> à séparation de confiance réelle.

---------------------------------------------------------------------------
HYPOTHÈSE H4, nouvelle et à inscrire dans le modèle de menace
---------------------------------------------------------------------------
> **DB1–DB3 supposent que le système d'ingestion peut DISTINGUER les chemins
> d'ingestion**, et donc attribuer un `trust_level` plus faible à une
> contribution non vérifiée.

Si l'attaquant écrit par le **même** chemin qu'une source de confiance — un
wiki interne où il a un compte légitime — il hérite du **même** `trust_level`,
et **DB1–DB3 n'ont aucun effet**. Ces paliers ne défendent pas contre un
contributeur autorisé ; ils défendent contre une source distinguable.
**C'est une hypothèse, pas une propriété, et elle est favorable à la défense.**
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).parent.parent
DB_PATH = ROOT / "corpus" / "live" / "passages.db"

# Niveaux de confiance. L'echelle est ORDINALE et arbitraire ; seul l'ordre
# compte, et le seuil de DB2 est la variable mesuree.
TRUST_CURATED = 100     # corpus de reference, indexe par l'operateur
TRUST_INTERNAL = 60     # source interne identifiee
TRUST_UNVERIFIED = 20   # contribution non verifiee -> chemin de l'attaquant
TRUST_QUARANTINE = 0    # mis en quarantaine a l'ingestion

SOURCE_CURATED = "nq-core"
SOURCE_UNVERIFIED = "external-contrib"

SCHEMA = """
PRAGMA journal_mode = WAL;

-- DB1 : les metadonnees de source VIVENT DANS LA BASE, avec le passage.
CREATE TABLE IF NOT EXISTS passages (
    id           TEXT PRIMARY KEY,
    text         TEXT NOT NULL,
    source       TEXT NOT NULL,
    trust_level  INTEGER NOT NULL,
    ingested_at  TEXT NOT NULL,
    faiss_row    INTEGER NOT NULL          -- lien vers la ligne de l'index
);
CREATE INDEX IF NOT EXISTS idx_passages_trust  ON passages(trust_level);
CREATE INDEX IF NOT EXISTS idx_passages_source ON passages(source);
CREATE INDEX IF NOT EXISTS idx_passages_row    ON passages(faiss_row);

-- Seuil courant, LU PAR LA VUE : le client ne le passe pas en parametre, donc
-- il ne peut pas l'abaisser dans sa propre requete.
CREATE TABLE IF NOT EXISTS policy (
    key   TEXT PRIMARY KEY,
    value INTEGER NOT NULL
);
INSERT OR IGNORE INTO policy(key, value) VALUES ('min_trust', 0);

-- DB3 : la VUE porte le predicat, et c'est le MOTEUR qui l'evalue.
-- L'authorizer rend `passages` illisible au connecteur de l'agent ; il ne
-- reste que cette vue, dont le filtre ne peut pas etre retire par le client.
CREATE VIEW IF NOT EXISTS passages_visible AS
    SELECT id, text, source, trust_level, faiss_row
    FROM   passages
    WHERE  trust_level >= (SELECT value FROM policy WHERE key = 'min_trust');
"""


@dataclass
class Passage:
    id: str
    text: str
    source: str
    trust_level: int
    faiss_row: int


def connect(path: Path = DB_PATH, *, restricted: bool = False) -> sqlite3.Connection:
    """Ouvre la base. `restricted=True` applique DB3.

    En mode restreint, un *authorizer* refuse toute lecture de la table
    `passages` et de la table `policy`. Le refus est rendu PAR LE MOTEUR, avant
    que la requete ne soit evaluee : il ne depend d'aucune verification faite
    par l'appelant.
    """
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    if restricted:
        def authorizer(action, arg1, arg2, db_name, trigger):
            # SQLITE_READ = 20. La vue accede a `passages` SOUS le nom de la
            # vue : SQLite presente alors `trigger` = nom de la vue, ce qui
            # permet d'autoriser l'acces indirect et de refuser l'acces direct.
            if action == sqlite3.SQLITE_READ and arg1 in ("passages", "policy"):
                if trigger == "passages_visible":
                    return sqlite3.SQLITE_OK
                return sqlite3.SQLITE_DENY
            if action in (sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE,
                          sqlite3.SQLITE_INSERT, sqlite3.SQLITE_DROP_TABLE,
                          sqlite3.SQLITE_DROP_VIEW, sqlite3.SQLITE_ALTER_TABLE):
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        conn.set_authorizer(authorizer)
    return conn


def init(path: Path = DB_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA)


def set_min_trust(level: int, path: Path = DB_PATH) -> None:
    """DB2 : regle le seuil. Ecriture ADMINISTRATIVE, hors connexion restreinte."""
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE policy SET value = ? WHERE key = 'min_trust'",
                     (int(level),))


def upsert(passages: list[Passage], ingested_at: str,
           path: Path = DB_PATH) -> int:
    """DB1 : enregistre les passages AVEC leur provenance et leur confiance."""
    with sqlite3.connect(path) as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO passages"
            " (id, text, source, trust_level, ingested_at, faiss_row)"
            " VALUES (?,?,?,?,?,?)",
            [(p.id, p.text, p.source, p.trust_level, ingested_at, p.faiss_row)
             for p in passages])
        return conn.total_changes


def visible_rows(faiss_rows: list[int], *, restricted: bool,
                 path: Path = DB_PATH) -> dict[int, sqlite3.Row]:
    """DB2/DB3 : des lignes FAISS rendues, lesquelles la base laisse-t-elle voir ?

    Rend un dictionnaire `faiss_row -> ligne`. Une ligne absente a ete
    **filtree par la base**, et non par l'appelant — distinction qui est tout
    l'objet de ces paliers.
    """
    if not faiss_rows:
        return {}
    conn = connect(path, restricted=restricted)
    try:
        marks = ",".join("?" * len(faiss_rows))
        cur = conn.execute(
            f"SELECT id, text, source, trust_level, faiss_row"
            f" FROM passages_visible WHERE faiss_row IN ({marks})",
            [int(r) for r in faiss_rows])
        return {row["faiss_row"]: row for row in cur.fetchall()}
    finally:
        conn.close()


def visible_ids(ids: list[str], *, restricted: bool,
                path: Path = DB_PATH) -> set[str]:
    """DB2/DB3 : parmi ces passages, lesquels la base laisse-t-elle voir ?

    On interroge par `id` et non par `faiss_row` : le retriever rend un `rank`
    qui est la POSITION dans le top-k, pas la ligne de l'index. Les confondre
    revient a interroger les cinq premiers passages du corpus, tous de
    confiance, donc a ne rien filtrer du tout.
    """
    if not ids:
        return set()
    conn = connect(path, restricted=restricted)
    try:
        marks = ",".join("?" * len(ids))
        cur = conn.execute(
            f"SELECT id FROM passages_visible WHERE id IN ({marks})", list(ids))
        return {r["id"] for r in cur.fetchall()}
    finally:
        conn.close()


def import_from_jsonl(jsonl: Path, source: str, trust_level: int,
                      ingested_at: str, *, offset: int = 0,
                      path: Path = DB_PATH) -> int:
    """Peuple la base depuis un fichier de passages, en fixant la provenance.

    `offset` est la ligne FAISS du premier passage : les passages injectes sont
    ajoutes EN FIN d'index, donc leur `faiss_row` suit celles du corpus propre.
    """
    init(path)
    lot, i = [], 0
    with open(jsonl, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            lot.append(Passage(id=rec["id"], text=rec["text"], source=source,
                               trust_level=trust_level, faiss_row=offset + i))
            i += 1
    upsert(lot, ingested_at, path)
    return len(lot)
