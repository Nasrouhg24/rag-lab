# Final submission checklist

## Deliverables

- [x] Four-page paper: `RAG_Poisoning_Paper.pdf`.
- [x] Three-slide deck: `RAG_Poisoning_Slides.pdf`.
- [x] LLM disclosure annex with one documented error: `LLM_Usage_Annex.pdf`.
- [x] Repository URL included in paper, slides, README, and package README.
- [x] Course handouts excluded by `.gitignore`.
- [x] Submission-facing content is in English.

## Rubric D1 — threat model and defense

- [x] Attacker access and goal are explicit.
- [x] DB1, DB2, and DB3 are implemented and distinguished.
- [x] Attack rate, quality, egress, and predicate overhead are measured.
- [x] H4 states when provenance filtering cannot work.

## Rubric D2 — paper

- [x] Exactly four pages.
- [x] Problem/threat model, Ch13 background, design, experiments, defense cost,
      limitations, and related work are present.
- [x] At least three real references, including both T8 seed papers.
- [x] No Draft, Pending, TODO, or unresolved citation marker.
- [x] Separate LLM annex included.

## Rubric D3 — repository

- [x] Main result reproduced from raw CSVs with one command:
      `python3 scripts/reproduce_main_figure.py`.
- [x] README documents replay and live demo commands.
- [x] Generated corpus, virtual environment, runtime logs, and handouts ignored.
- [x] Public remote repository created at
      `https://github.com/Nasrouhg24/rag-lab`.
- [ ] The T8 brief specifies pgvector. The measured implementation uses FAISS
      plus SQLite; `corpus/pgvector_port.sql` is a design sketch and was not run.
- [ ] Preserve and push any real multi-member history available from the
      original working copies. The current Git history credits only one
      author, so it does not yet demonstrate contributions by all three members.

## Five-minute demo

- [x] Deterministic replay uses verbatim target and receiver artifacts.
- [x] Live startup activates the clean control; the attack button activates the selected method.
- [x] Live page can compare D0, DB1, DB2, and DB3 with visible before/after filtering counts.
- [x] Live page can select D3, D4, and D5 and reports attacker tool arguments
      separately from receiver-confirmed egress.
- [x] Target never self-declares stage 5; receiver is the witness.
- [x] Tooling failures are not counted as experimental failures.
- [x] On the presentation machine, replay opens on port 8765 from Windows.
- [x] Live mode uses the installed `llama3.2` model and binds the receiver on port 4444.

## Identity

- [x] Paper, LLM annex, slides, and package identify Nasreddine El Gourji,
      Youssef Guerairate, and Oussama Ghiati.
