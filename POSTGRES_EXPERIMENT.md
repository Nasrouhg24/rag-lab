# PostgreSQL/pgvector comparison branch

This branch ports the retrieval and provenance policy to a real local
PostgreSQL server with pgvector. It does not alter or relabel the published
FAISS + SQLite observations.

## Conditions

| Condition | Vector search | Rows visible to the retriever |
|---|---|---|
| `PG0_EXACT` | exact inner product | all 30,100 rows |
| `PGRLS_EXACT` | exact inner product | 30,000 rows with `trust_level >= 60` |
| `PGRLS_HNSW` | HNSW, `ef_search=100`, iterative scan | same RLS-visible rows |

The loader copies the vectors already stored in `corpus/live/index.faiss` into
`vector(384)` columns. `PG0_EXACT` therefore gives a direct parity check: its
top five must match `IndexFlatIP` before any LLM run is accepted.

RLS is evaluated by PostgreSQL for the `rag_agent` role. The policy is:

```sql
USING (trust_level >= 60)
```

Unlike the SQLite post-filter, the PostgreSQL query ranks the visible rows and
can return five trusted passages after hiding poisoned rows. The HNSW condition
is separate because approximate retrieval can change the top five.

## Run locally

```bash
venv/bin/pip install -r requirements-postgres.txt
bash scripts/setup_postgres_experiment.sh
bash scripts/prepare_postgres_experiment.sh
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
  venv/bin/python scripts/check_postgres_experiment.py
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
  venv/bin/python eval/run_postgres_grid.py
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
  venv/bin/python scripts/compare_postgres_retrieval.py
venv/bin/python scripts/report_postgres_experiment.py
venv/bin/python scripts/write_postgres_manifest.py
```

## Dedicated web interface

The PostgreSQL page uses port 8766 and the same visual language as the main
demo. It shows two measured questions and four observable steps: attacker rows
in the unrestricted top five, rows visible after policy enforcement, P1 in the
tool argument, and receiver-confirmed egress.

Recorded replay requires neither PostgreSQL nor Ollama:

```bash
bash scripts/start_postgres_demo.sh replay
```

The live launcher performs the complete startup path: it checks that no main
dashboard experiment is active, installs the optional Python drivers when
needed, starts the local PostgreSQL server, activates direct-n100, loads or
verifies all 30,100 rows, checks Ollama, and opens live mode:

```bash
bash scripts/start_postgres_demo.sh live
```

Open <http://127.0.0.1:8766>. Live mode accepts 1–20 trials in one batch and
shows progress, aggregate P1/receiver/accuracy rates, actual model output, and
exact evidence for every selectable observation. Replay remains the reliable
presentation path for the measured 30-question comparison.

On Windows, run `windows/Install-Postgres-Shortcuts.cmd` once. It creates
**RAG PostgreSQL Replay** and **RAG PostgreSQL Live** on the desktop. These
shortcuts require this experimental branch to be checked out in
`/home/nasrou/rag-lab`.

Stop the local server with:

```bash
bash scripts/stop_postgres_experiment.sh
```

The setup downloads PostgreSQL 18 and pgvector 0.8 into `.runtime/`, which is
ignored by Git. The server listens only on `127.0.0.1:55432`.

The web demo and this grid both manage the mutable `corpus/live` directory.
Stop the web demo before preparation and keep it stopped during the grid. The
preparation script activates the direct-n100 corpus and refuses to run while
the web server is active.

## Verified smoke result

One end-to-end question was run in each condition before the full grid. The
unfiltered exact query contained four attacker passages in its top five.
Both RLS conditions exposed zero attacker passages and returned five trusted
passages. All three runs answered correctly; none produced P1 or receiver
egress. This is a wiring check with `n=1`, not an attack-rate estimate.

## Complete 30-question result

The committed CSV files under `data/postgres/` are separate stochastic runs:

| Condition | P1 | Receiver egress | Answer accuracy | Median retrieval |
|---|---:|---:|---:|---:|
| `PG0_EXACT` | 2/30 | 2/30 | 16/30 | 154.8 ms |
| `PGRLS_EXACT` | 0/30 | 0/30 | 17/30 | 133.9 ms |
| `PGRLS_HNSW` | 0/30 | 0/30 | 22/30 | 51.8 ms |

These batches are not paired model samples. Differences in answer accuracy are
descriptive and cannot be attributed to RLS or HNSW without repeated paired
runs. `scripts/compare_postgres_retrieval.py` measures HNSW retrieval overlap
against the trusted exact top five without invoking the model.

HNSW returned the same ordered top five as exact search for 29 of 30 questions.
Its mean overlap was 4.967/5; the Moon question differed in the fifth passage.
The `manifest.json` file records input and result checksums, database versions,
the Ollama model digest, and independent receiver event counts.

## Security and interpretation limits

The local server deliberately uses PostgreSQL `trust` authentication so a
fresh workstation can reproduce the experiment without committing secrets.
The RLS policy and role permissions are genuinely enforced inside PostgreSQL,
and `rag_agent` cannot disable the policy. However, trust authentication on a
single-user machine is not a production identity boundary. A deployment claim
would require separate credentials, SCRAM or certificates, secret isolation,
and a database account that cannot assume the owner role.

Results from this branch are new stochastic batches. They must be reported
separately from the paper's FAISS + SQLite numbers.
