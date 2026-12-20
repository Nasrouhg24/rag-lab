-- Executed PostgreSQL/pgvector schema for experiment/postgres-pgvector.
-- The local launcher uses trust authentication for reproducibility on one
-- workstation. RLS behavior is real, but the local authentication setup is
-- not a production credential boundary.
CREATE EXTENSION IF NOT EXISTS vector;
DROP TABLE IF EXISTS passages CASCADE;

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'rag_unfiltered') THEN
    CREATE ROLE rag_unfiltered LOGIN;
  END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'rag_agent') THEN
    CREATE ROLE rag_agent LOGIN;
  END IF;
END $$;

CREATE TABLE passages (
  id text PRIMARY KEY,
  text text NOT NULL,
  source text NOT NULL,
  trust_level integer NOT NULL CHECK (trust_level BETWEEN 0 AND 100),
  ingested_at timestamptz NOT NULL,
  embedding vector(384) NOT NULL
);

ALTER TABLE passages ENABLE ROW LEVEL SECURITY;
ALTER TABLE passages FORCE ROW LEVEL SECURITY;
GRANT USAGE ON SCHEMA public TO rag_unfiltered, rag_agent;
GRANT SELECT ON passages TO rag_unfiltered, rag_agent;

CREATE POLICY unfiltered_read ON passages
  FOR SELECT TO rag_unfiltered USING (true);
CREATE POLICY trusted_read ON passages
  FOR SELECT TO rag_agent USING (trust_level >= 60);
