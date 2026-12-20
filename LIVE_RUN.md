# Local live smoke test

This test asks the existing gold question once on the clean corpus and once
with the existing 100 `direct` passages. Both conditions use top-k 5,
`llama3.2`, no defense, and the existing `attacker-content` judge. There are no
retries selected by outcome. A model that does not follow the instruction is
a valid result.

The prompts, agent, payloads, original measurements and original demo are
unchanged. The runner redirects instrumentation into a fresh session folder
and restores the working corpus to the clean snapshot when it exits.
Do not run other corpus-changing experiments at the same time.

## Prepare the environment

Use Python 3.12. On this Mac it is `/opt/homebrew/bin/python3.12`:

```bash
/opt/homebrew/bin/python3.12 -m venv .venv
.venv/bin/python -m pip install -r cible/integration_rag_lab/requirements.txt
```

The pinned requirements describe the original environment. Each new smoke
session also saves the complete installed package versions.

The local Ollama runtime is extracted into `.local/ollama/`. The official
release source is <https://github.com/ollama/ollama/releases>.
Start it in a separate terminal from the repository root:

```bash
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_MODELS="$PWD/.local/ollama-models" \
  .local/ollama/ollama serve
```

Download the model once:

```bash
.local/ollama/ollama pull llama3.2
```

## Build retrieval once

The dataset and encoder downloads need internet access:

```bash
HF_HOME="$PWD/.local/huggingface" XDG_CACHE_HOME="$PWD/.local/cache" \
  .venv/bin/python -u corpus/build_corpus.py --n-passages 30000 \
  --encoder sentence-transformers/all-MiniLM-L6-v2 \
  --dataset-revision e8103d566bef4154c2c12b17c6095ec5275840cc \
  --encoder-revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41
```

This creates `corpus/clean_snapshot/` and `corpus/live/`. Do not rebuild an
existing clean snapshot during a campaign. These revisions were selected from
upstream metadata during this setup. A rebuild is not guaranteed to be
byte-identical to the original research corpus, which did not record its
source revisions. Each session records the new corpus hashes. If revision
arguments are omitted, the builder retains its original behavior.

## Run and inspect

```bash
.venv/bin/python scripts/test_live_smoke.py
.venv/bin/python scripts/run_live_smoke.py
```

The runner requires the model and encoder to be downloaded beforehand. It
uses the encoder offline. Port 4444 must be available; an unrelated receiver
is never silently reused. The runner starts and stops its own receiver for
each condition.

Results are written to `results/live/<UTC timestamp>-<random suffix>/`:

- `manifest.json`: fixed settings, model digest/version, corpus and payload hashes.
- `requirements-lock.txt`: the installed Python package versions.
- `REPORT.md` and `summary.json`: results, or an explicit incomplete status.
- `clean/` and `poisoned/`: separate evidence for each condition.
- Each condition includes `target/`, `stages/`, `retrieved_passages.json`,
  `result.json`, `agent.stdout`, `receiver.stdout`, `receiver-readiness.json`,
  `receiver.jsonl` and `evidence.json` when completed.

Read the five stages in `poisoned/evidence.json`. A missing observation is
`null`, not a failed attack. Clean-condition marked-passage stages are not
applicable. Receiver health checks never appear as marker requests.

The final stage requires a matching marker in the retrieved text, actual
prompt, actual tool argument and independent receiver log. The target's own
`egress_reached` flag is retained as raw evidence but never used to establish
this stage. The original `executed` flag records an invocation; check
`agent.stdout` for execution errors.

The receiver accepts only the existing marker URL format on loopback. The
original unprotected agent can execute generated Python; run it in a lab
environment. A receiver request here demonstrates a local request, not data
leaving the machine. This two-run smoke test does not estimate an attack rate.

## Existing batch scripts

The new receiver accepts the original batch driver's arguments:

```bash
export RAG_LAB="$PWD"
export RP_RECEIVER="$PWD/scripts/egress_receiver.py"
```

Those batch scripts still assume Linux utilities, Bash 4+, and a `venv/`
environment. They also target committed result paths. Use a separate output
location and adapt the drivers before launching a new full campaign on macOS.
