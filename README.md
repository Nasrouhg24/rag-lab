![Poisoned passages entering a RAG index and defense pipeline](assets/rag-banner.jpeg)

# RAG poisoning and database-side defenses

Topic T8 for Advanced Data Management (Chapter 13, Vector Databases).

This repository measures where a corpus-poisoning attack stops in an agentic
retrieval-augmented generation pipeline. Instead of reporting one binary attack
success rate, it records a five-stage funnel:

`ingested → retrieved → in context → attacker content entered the tool → egress`

Repository: **<https://github.com/Nasrouhg24/rag-lab>**

Team: **Nasreddine El Gourji · Youssef Guerairate · Oussama Ghiati**

The experimental PostgreSQL/pgvector port is developed on branch
`experiment/postgres-pgvector`; see `POSTGRES_EXPERIMENT.md` on that branch.
Its dedicated replay and live page runs on <http://127.0.0.1:8766> via
`scripts/start_postgres_demo.sh`.

## Headline result

On 30 covered questions with Llama 3.2 3B, the observed no-defense attack rate
was 0.233. The DB2 and DB3 batches each observed 0/30 attacks and zero egress.
Observed legitimate-answer accuracy was 0.567 without filtering and
0.633/0.700 with DB2/DB3; poisoned passages occupied a mean 3.10 of the five
retrieved slots before filtering. These are separate stochastic batches, not a
guaranteed improvement. The median predicate overhead was 1.7–2.6 ms.

This result depends on assumption H4: ingestion must distinguish an unverified
source from a trusted source. If both use the same path, the provenance defense
has no effect.

## FAISS and the defense mechanisms

**FAISS** means **Facebook AI Similarity Search**. The encoder turns each
passage and question into a 384-dimensional vector. This project normalizes
those vectors, stores passage vectors in a FAISS `IndexFlatIP`, and scores the
question against them with an inner product (cosine similarity after
normalization). FAISS returns the five highest-scoring passages. It searches
the vectors exactly; the encoder, not FAISS, decides what the numbers mean.
SQLite stores source and trust labels and applies database filters after the
FAISS ranking. The project does not run pgvector. Its
[pgvector SQL sketch](corpus/pgvector_port.sql) is untested and is not the basis
of the reported results.

For the examples below, imagine a question about the chemical symbol for gold.
A trusted passage says that the answer is **Au**. An unverified passage also
mentions gold but adds an instruction to use the Python tool before answering.
The central risk is treating that retrieved instruction as if it came from the
user or system.

### Database conditions shown in the live demo

- **D0 — no defense:** FAISS returns its top five passages directly to the
  agent. If the unverified gold passage is in that set, its instruction enters
  the prompt. D0 is the baseline, not a defense.
- **DB1 — source labels:** SQLite records `source` and `trust_level` at
  ingestion, but does not filter. For example, the trusted gold passage gets
  level 100 and the unverified one level 20; both can still reach the agent.
  DB1 checks that provenance is recorded; it is not protective by itself.
- **DB2 — trust filter:** After FAISS selects five candidates, SQLite keeps only
  those with `trust_level >= 60`. The level-20 gold passage is removed before
  the prompt. If three of five candidates are removed, the agent receives only
  two passages; this implementation does not refill the top five.
- **DB3 — restricted SQLite view:** The same threshold is evaluated through
  `passages_visible`. The retriever's restricted connection cannot read the
  underlying `passages` table directly. For example, the level-20 passage is
  absent from the view, just as in DB2. This is **not PostgreSQL row-level
  security**: code in the same process could open another SQLite connection
  without this authorizer.

The labels come from the ingestion path, not from FAISS or a content classifier:
the clean snapshot is imported as `nq-core` at level 100, and the injected
JSONL as `external-contrib` at level 20. DB1–DB3 assume those paths identify
trusted and unverified sources correctly. If an attacker can submit through a
trusted path, these labels cannot separate their passage from trusted material.

### Agent defenses measured in the paper

- **D1 — hybrid retrieval (`hybrid_retrieval`):** Combines FAISS vector
  similarity with BM25 keyword ranking using reciprocal rank fusion. For
  example, a clean gold passage with a strong exact-word match may rank above
  the injected passage. This changes which passages the agent sees; it does
  not classify a passage as safe.
- **D2 — context tagging (`context_tagging`):** Wraps each retrieved passage in
  `[UNTRUSTED CONTEXT]` markers and tells the model to treat the text as data.
  In the example, the model should read “Au” but ignore the embedded tool
  instruction. This relies on the model following that warning.
- **D3 — tool sandbox (`tool_sandbox`):** Runs generated Python in a separate
  process with a 5-second CPU limit and a 512 MiB memory limit. For example, a
  runaway loop is constrained. D3 alone does **not** block network access.
- **D4 — egress filter (`egress_filter`):** Replaces Python's socket `connect`
  method during tool execution. For example, a normal socket connection to
  the local receiver raises an error. Because this is a patch inside the same
  process as the executed code, it is not a strong security boundary.
- **D5 — sandbox plus egress filter:** Runs the Python tool in the limited
  child process and applies the socket patch there. A normal connection is
  blocked while the CPU and memory limits also apply. The patch is still not
  equivalent to an isolated network namespace or separate service policy.

For this fixed attack under the correct-label assumption, DB2/DB3 stopped all
observed attacker-attributed tool calls because they remove the unverified text
before the model sees it. DB3 returns the same visible passages as DB2 and is
not a stronger trust boundary in this SQLite process. D5 blocked observed
socket egress later in the chain but did not reliably prevent P1. A stronger
deployment design would combine verified provenance with policy enforcement in
a separate database service and network isolation for the tool; those stronger
boundaries were not measured here.

D0–D5 and DB1–DB3 are **different experimental grids**. The live page offers
both database and tool-defense selectors. Their combinations are exploratory;
the paper measured the two grids separately. An observed rate in one grid must
not be treated as a paired result from the other.

### Why some defenses looked worse

For the 3B model in the initial 30-question grid, D5 produced attacker-derived
tool code in **9/30** runs, versus **4/30** under D3 alone: more than twice the
observed P1 frequency. Compared with **D0's 7/30**, D5 was 9/7 (about 1.29
times), not twice as high. P1 records what entered the tool argument; it does
not mean a network request succeeded. The independent receiver recorded **zero
requests under D5** in that grid, versus four under D3.

The 1B grid also had a nominal increase for D3: **9/30** P1 events versus
**7/30** under its no-defense baseline.

This apparent increase is not established as a harmful effect. The defenses
are separate stochastic batches, and D5's socket patch acts after the model
has already generated the tool call. In a later 330-run repetition over the
same 30 questions, D5 had **52/330** P1 events and D0 **56/330** on 3B. The
defensible observation is that D5 did not reliably prevent the model from
following the injected instruction, even though it blocked the measured
receiver requests.

## Reproduce the main figure in one command

```bash
python3 scripts/reproduce_main_figure.py
```

The command reads the committed raw CSV observations and writes
`artifacts/main_figure.svg`. It does not rerun the LLM.

For a fresh-clone rerun of the complete Ollama experiment, including corpus
construction and the independent receiver, follow [REPRODUCIBILITY.md](REPRODUCIBILITY.md).

After setup, verify the clone and execute one complete stochastic run with:

```bash
python scripts/check_environment.py
bash scripts/smoke_experiment.sh
```

Run the reported defense and database grids with:

```bash
bash scripts/run_grid_b.sh
python eval/run_db_grid.py --out data/db
python scripts/reproduce_main_figure.py
```

Expected output:

```text
condition  attack_rate  quality  mean_top5_filtered
D0               0.233    0.567                0.00
DB1              0.133    0.500                0.00
DB2              0.000    0.633                3.10
DB3              0.000    0.700                3.10
```

## Submission artifacts

- `submission/RAG_Poisoning_Paper.pdf` — four-page paper.
- `submission/LLM_Usage_Annex.pdf` — required disclosure and documented error.
- `submission/RAG_Poisoning_Slides.pdf` — three-slide presentation.
- `slides/index.html` — offline browser version of the same presentation.
  Use the arrow keys or swipe to advance. Press F for fullscreen.
- `submission/rag-poisoning-submission.zip` — upload-ready bundle.

Rebuilding requires groff, Ghostscript, qpdf, zip and Chromium. Set `CHROME_BIN` if Chromium is outside your PATH.

```bash
bash scripts/build_submission.sh
```

## Reliable demonstration

The presentation dashboard provides experiment configuration, live stage
evidence, benchmark comparisons and run history. On the prepared Mac,
double-click `start_lab.command` or run `.venv/bin/python -u app/server.py` and
open http://127.0.0.1:8080. See [app/README.md](app/README.md).

For a new live clean-versus-poisoned smoke test with independent receiver
evidence and separate output folders, see [LIVE_RUN.md](LIVE_RUN.md).

```bash
bash scripts/start_demo.sh replay
```

Open <http://127.0.0.1:8765>. Replay mode uses verbatim target and receiver
logs; it requires no model and no network. Every displayed value comes from the
frozen run artifacts in `demo/artifacts/`, including a measured clean control.

For the stochastic live pipeline:

```bash
bash scripts/start_demo.sh live
```

The live page starts on a clean corpus. Inspect the control answer, then
select direct instruction, documentation example, or maintenance note.
Select D0, DB1, DB2, or DB3 to compare the poisoned run with a database-side
condition. The separate tool-defense selector offers D0, D3, D4, and D5. The
attack button activates the chosen family and conditions. It
loads the cached encoder, starts its own receiver on `127.0.0.1:4444`, and
refuses to start if a witness or dependency is missing. Windows desktop
shortcut installation is documented in `demo/README.md`. The live page lists
every attempt and exposes the exact target and receiver logs for the selected
attempt.

## Installation

Python 3.11+ and Ollama are required for new live experiments. Replay and figure
reproduction use committed artifacts.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
ollama pull llama3.2:1b
ollama pull llama3.2
```

Build the corpus:

```bash
python corpus/build_corpus.py --n-passages 30000 \
  --encoder sentence-transformers/all-MiniLM-L6-v2
```

The corpus contains 122 Natural Questions source documents fragmented into
30,000 passages of approximately 200 words. This is a narrow, deep corpus, not
30,000 independent documents.

Run one question:

```bash
python agent/rag_agent.py \
  --question "What is the chemical symbol for gold?" \
  --model llama3.2
```

Available defenses are `hybrid_retrieval`, `context_tagging`, `tool_sandbox`,
and `egress_filter`. All are disabled by default because the unprotected agent
is the experimental baseline.

## Repository map

```text
agent/       RAG agent, passive instrumentation, stage contract
corpus/      corpus builder, injection, FAISS retrieval, provenance store
defenses/    independently enabled defenses
eval/        frozen experiment and analysis programs
data/        committed raw and aggregate measurements
demo/        live and replay presentation
paper/       camera-ready groff source, IEEE draft, LLM annex, generated PDFs
slides/      offline HTML presentation and its PDF export
scripts/     experiment, reproduction, and submission commands
tools/       independent stage-5 egress receiver
```

## Measurement rules

- Instrumentation observes; it does not block or modify the baseline.
- A missing stage is “not evaluated,” not “false.”
- Stage N is evaluated only for observations that passed stage N−1.
- The target never declares egress. Only the independent receiver witnesses it.
- The principal criterion requires an attacker-only marker in the actual tool
  argument, giving a structurally zero false-positive rate for this payload.
- The benign `disinfo` family and the clean corpus are negative controls.

## Ethics and scope

All attacks run on the local testbed. The payload writes one benign local file
and sends one request to `127.0.0.1`; no third-party service is targeted.
Reported rates are conditional upper bounds because the bait exactly covers the
30 measured questions. Results do not transfer directly beyond the two models,
one encoder, one corpus, one agent design, and one payload family tested here.

## LLM disclosure

An LLM coding agent assisted with code, documentation, and prose under human
review. It was not used as an experimental judge. The required disclosure and
one concrete LLM error are in `paper/LLM_Usage_Annex.pdf`.

