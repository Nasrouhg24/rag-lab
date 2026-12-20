# RAG poisoning and database-side defenses

Topic T8 for Advanced Data Management (Chapter 13, Vector Databases).

This repository measures where a corpus-poisoning attack stops in an agentic
retrieval-augmented generation pipeline. Instead of reporting one binary attack
success rate, it records a five-stage funnel:

`ingested → retrieved → in context → attacker content entered the tool → egress`

Repository: **<https://github.com/Nasrouhg24/rag-lab>**

Team: **Nasreddine El Gourji · Youssef Guerairate · Oussama Ghiati**

## Headline result

On 30 covered questions with Llama 3.2 3B, the no-defense attack rate is 0.233.
Database-side provenance filtering (DB2/DB3) reduces it to 0.000 and observed
egress to zero. Legitimate-answer quality rises from 0.567 to 0.633/0.700
because poisoned passages previously occupied 3.10 of the five retrieved slots.
The median predicate overhead is 1.7–2.6 ms.

This result depends on assumption H4: ingestion must distinguish an unverified
source from a trusted source. If both use the same path, the provenance defense
has no effect.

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
- `submission/rag-poisoning-submission.zip` — upload-ready bundle.

Rebuild all artifacts with:

```bash
bash scripts/build_submission.sh
```

## Reliable demonstration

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
condition. The attack button activates the chosen family and condition. It
loads the cached encoder, starts its own receiver on `127.0.0.1:4444`, and
refuses to start if a witness or dependency is missing. Windows desktop shortcut installation is
documented in `demo/README.md`. The live page lists every attempt and exposes
the exact target and receiver logs for the selected attempt.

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
slides/      three-slide HTML and PDF versions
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

