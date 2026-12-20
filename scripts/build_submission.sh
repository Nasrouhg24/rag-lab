#!/usr/bin/env bash
# Build the local submission PDFs with tools available on the lab machine.
set -euo pipefail
cd "$(dirname "$0")/.."

build_dir="$(mktemp -d)"
trap 'rm -rf "$build_dir"' EXIT

python3 scripts/reproduce_main_figure.py

# The authoritative venue source is paper/main.tex (IEEEtran). This fallback
# renderer makes the checked four-page PDF on the offline lab host, where a TeX
# distribution is not installed. On a host with MiKTeX/TeX Live, compile the
# IEEE source twice instead.
pandoc paper/main.tex -t ms -o "$build_dir/paper.ms"
tbl paper/groff_preamble.roff "$build_dir/paper.ms" | groff -Tps > "$build_dir/paper.ps"
ps2pdf "$build_dir/paper.ps" paper/RAG_Poisoning_Paper.pdf

groff -Tps paper/llm_annex.roff > "$build_dir/annex.ps"
ps2pdf "$build_dir/annex.ps" paper/LLM_Usage_Annex.pdf

groff -Tps -P-pa4 -P-l slides/presentation.roff > "$build_dir/slides.ps"
ps2pdf "$build_dir/slides.ps" slides/RAG_Poisoning_Slides.pdf

test "$(qpdf --show-npages paper/RAG_Poisoning_Paper.pdf)" = 4
test "$(qpdf --show-npages paper/LLM_Usage_Annex.pdf)" = 1
test "$(qpdf --show-npages slides/RAG_Poisoning_Slides.pdf)" = 3

echo "OK: paper=4 pages, LLM annex=1 page, slides=3 pages"
