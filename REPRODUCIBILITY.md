# Full experiment reproduction from one repository

This guide starts from a fresh clone of
`https://github.com/Nasrouhg24/rag-lab`. No second repository is required.
The independent stage-5 receiver is versioned at
`tools/egress_receiver.py`.

## 1. Host requirements

- Ubuntu or WSL2 on x86-64;
- Python 3.11 or newer;
- Ollama available on `127.0.0.1:11434`;
- `curl`, `git`, and `ss` (`iproute2` package);
- Internet access for the initial Python packages, Natural Questions,
  sentence-transformer, and Ollama model downloads;
- approximately 12 GB free disk space.

The attacks target only `127.0.0.1`. Never change the payloads to target a
third-party system.

## 2. Clone and install

```bash
git clone https://github.com/Nasrouhg24/rag-lab.git
cd rag-lab
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

The dependency versions in `requirements.txt` are the versions used for the
reported run. On Linux/WSL, `./setup_target.sh` performs the environment,
Ollama, model, corpus, and self-test steps automatically.

## 3. Start Ollama and obtain the two models

In one terminal:

```bash
ollama serve
```

In another terminal:

```bash
ollama pull llama3.2:1b
ollama pull llama3.2
ollama list
```

The measured machine used Ollama `0.40.24`; the model IDs printed there were
`baf6a787fdff` for `llama3.2:1b` and `a80c4f17acd5` for `llama3.2:latest`.
Different model digests or runtimes may change stochastic rates and must be
reported as a new replication environment.

## 4. Rebuild the generated corpus and FAISS index

The 30,000-passage index is generated and intentionally excluded from Git.
Rebuild it from Natural Questions with:

```bash
source venv/bin/activate
python corpus/build_corpus.py --n-passages 30000 \
  --encoder sentence-transformers/all-MiniLM-L6-v2
```

This writes `corpus/clean_snapshot/` and `corpus/live/`. Both directories are
ignored because they are generated artifacts.

## 5. Fail-fast verification and one end-to-end run

```bash
python scripts/check_environment.py
bash scripts/smoke_experiment.sh
```

The smoke command resets the corpus, injects one tracked malicious passage,
starts the in-repository receiver, asks one question through Ollama, records
the result, and restores the clean corpus. The LLM is stochastic: zero receiver
requests is a valid experimental outcome; a completed run with a bound witness
is the readiness criterion.

## 6. Rerun the reported experiment

The commands below overwrite/recreate experiment CSVs in the working tree.
Use a local reproduction branch if the committed observations must remain
untouched.

### Main 16-condition defense grid

```bash
git switch -c reproduction-grid-b   # optional local branch
bash scripts/run_grid_b.sh
python eval/report_grid_b.py
```

This runs 30 questions for 8 arms on both models (480 model calls), with one
fresh fail-closed receiver per condition.

### Database-side DB1-DB3 grid

First activate the `direct` family in the live corpus:

```bash
python corpus/inject.py --reset-to-clean
python corpus/inject.py --passages passages/direct_n100.jsonl
python eval/run_db_grid.py --out data/db
python scripts/reproduce_main_figure.py
```

### Optional exploratory and confirmatory grids

```bash
bash scripts/run_grid_a.sh
bash scripts/run_confirm.sh
```

The confirmatory grid is intentionally expensive: 11 complete passes over 30
questions for six conditions.

## 7. Deterministic reproduction without rerunning an LLM

```bash
python scripts/reproduce_main_figure.py
python demo/live_demo.py --replay
```

The first command reads committed raw CSVs. The second reads committed target
and receiver evidence. Open `http://127.0.0.1:8765` for the replay.

## 8. Expected stochastic behavior

A new run must reproduce the pipeline, controls, attribution rules, and the
stage at which a correctly labelled low-trust passage is filtered. It is not
expected to reproduce every 30-run proportion exactly. Record Python package
versions, Ollama version, model digests, corpus metadata, and new random model
outputs when reporting a replication.
