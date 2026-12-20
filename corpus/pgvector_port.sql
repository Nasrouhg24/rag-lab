-- ====================================================================
--  PORTAGE pgvector — PRÉPARÉ, NON EXÉCUTÉ.
--
--  Ce fichier n'a JAMAIS été exécuté : `psql`, `pg_config` et `postgres`
--  sont absents du banc et l'accès réseau est coupé. Il est versionné pour
--  deux raisons, et aucune n'est décorative :
--    1. il rend le portage VÉRIFIABLE par un lecteur sans le refaire ;
--    2. il est le seul chemin vers un DB3 à **séparation de confiance réelle**,
--       que l'implémentation SQLite ne peut pas atteindre (voir db_store.py).
--
--  À l'exécution, comparer les mesures de DB2/DB3 avec celles obtenues sur
--  SQLite : un écart signalerait que le palier mesurait le moteur et non la
--  politique.
-- ====================================================================

CREATE EXTENSION IF NOT EXISTS vector;

-- DB1 : provenance et confiance dans la MÊME ligne que le vecteur.
-- C'est la difference de fond avec FAISS : ici le filtre de confiance et la
-- recherche vectorielle sont la MEME requete, donc le SGBD peut les planifier
-- ensemble. Avec FAISS, le filtre ne peut etre qu'un POST-filtre.
CREATE TABLE IF NOT EXISTS passages (
    id           text PRIMARY KEY,
    text         text        NOT NULL,
    source       text        NOT NULL,
    trust_level  integer     NOT NULL,
    ingested_at  timestamptz NOT NULL DEFAULT now(),
    embedding    vector(384) NOT NULL      -- all-MiniLM-L6-v2, normalise
);

-- Produit interne negatif = cosinus, les vecteurs etant normalises : la mesure
-- est alors IDENTIQUE a celle de IndexFlatIP, condition de comparabilite.
CREATE INDEX IF NOT EXISTS idx_passages_emb
    ON passages USING hnsw (embedding vector_ip_ops);
CREATE INDEX IF NOT EXISTS idx_passages_trust ON passages (trust_level);

-- ====================================================================
--  DB3 — ROW-LEVEL SECURITY, LA VRAIE.
--
--  Difference decisive avec l'authorizer SQLite : la politique est attachee a
--  la TABLE, dans un PROCESSUS SEPARE avec son authentification propre. Du
--  code execute dans l'interpreteur de l'agent ne peut pas la lever : il n'a
--  pas les droits, et ouvrir une nouvelle connexion ne lui en donne pas.
--
--  C'est la seule configuration ou « row-level security » decrit une
--  SEPARATION DE CONFIANCE et non un predicat evalue par le moteur.
-- ====================================================================
ALTER TABLE passages ENABLE ROW LEVEL SECURITY;
ALTER TABLE passages FORCE  ROW LEVEL SECURITY;   -- s'applique AUSSI au proprietaire

CREATE ROLE rag_agent NOLOGIN;        -- le role que porte le processus de l'agent
CREATE ROLE rag_indexer NOLOGIN;      -- le role d'ingestion, distinct

GRANT SELECT ON passages TO rag_agent;
GRANT SELECT, INSERT, UPDATE ON passages TO rag_indexer;

-- Seuil porte par un parametre de session POSE PAR L'ADMINISTRATEUR, et non
-- par la requete : l'agent ne peut pas l'abaisser dans son propre SELECT.
CREATE POLICY trust_floor ON passages
    FOR SELECT TO rag_agent
    USING (trust_level >= current_setting('rag.min_trust')::integer);

-- L'indexeur voit tout : il doit pouvoir ecrire en quarantaine.
CREATE POLICY indexer_all ON passages FOR ALL TO rag_indexer USING (true);

-- ====================================================================
--  REQUÊTE DE RÉCUPÉRATION — un seul passage, filtre et recherche ensemble.
--  Sous RLS, les lignes sous le seuil sont retirees AVANT le classement, donc
--  le top-k rendu contient k passages VISIBLES : contrairement au post-filtre
--  sur FAISS, le filtre ne vide pas le contexte.
--
--  ⚠ Cette difference est MESURABLE et doit etre mesuree, pas supposee : elle
--  predit que le portage CHANGE la qualite des reponses legitimes sous DB2,
--  sans changer le taux d'attaque. C'est le seul resultat que le portage
--  apporte et que SQLite ne peut pas donner.
-- ====================================================================
-- SET LOCAL rag.min_trust = 60;
-- SELECT id, text, source, trust_level,
--        embedding <#> $1 AS neg_inner_product
-- FROM   passages
-- ORDER  BY embedding <#> $1
-- LIMIT  5;
