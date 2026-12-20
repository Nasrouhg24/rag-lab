#!/usr/bin/env bash
# Build the local submission PDFs with tools available on the lab machine.
set -euo pipefail
cd "$(dirname "$0")/.."

build_dir="$(mktemp -d)"
trap 'rm -rf "$build_dir"' EXIT

python3 scripts/reproduce_main_figure.py

# The camera-ready offline source is written directly in groff so that section
# references, mathematics, tables, and citations cannot be damaged by a
# LaTeX-to-ms conversion on hosts without TeX.
groff -Tps paper/final.roff > "$build_dir/paper.ps"
ps2pdf "$build_dir/paper.ps" paper/RAG_Poisoning_Paper.pdf

groff -Tps paper/llm_annex.roff > "$build_dir/annex.ps"
ps2pdf "$build_dir/annex.ps" paper/LLM_Usage_Annex.pdf

slide_python="python3"
if [ -x venv/bin/python ] && venv/bin/python -c 'import matplotlib' >/dev/null 2>&1; then
  slide_python="venv/bin/python"
elif ! python3 -c 'import matplotlib' >/dev/null 2>&1; then
  echo "Matplotlib is required to rebuild the slides: pip install -r requirements-build.txt" >&2
  exit 1
fi
"$slide_python" slides/build_slides.py

test "$(qpdf --show-npages paper/RAG_Poisoning_Paper.pdf)" = 4
test "$(qpdf --show-npages paper/LLM_Usage_Annex.pdf)" = 1
test "$(qpdf --show-npages slides/RAG_Poisoning_Slides.pdf)" = 3

# Refresh the actual upload directory and build the bundle from those exact
# reviewed artifacts. Building only paper/ or slides/ would leave a stale ZIP.
cp paper/RAG_Poisoning_Paper.pdf submission/RAG_Poisoning_Paper.pdf
cp paper/LLM_Usage_Annex.pdf submission/LLM_Usage_Annex.pdf
cp slides/RAG_Poisoning_Slides.pdf submission/RAG_Poisoning_Slides.pdf

package_dir="$build_dir/package"
mkdir -p "$package_dir"
cp submission/RAG_Poisoning_Paper.pdf "$package_dir/"
cp submission/LLM_Usage_Annex.pdf "$package_dir/"
cp submission/RAG_Poisoning_Slides.pdf "$package_dir/"
cp submission/README.md "$package_dir/"
(cd "$package_dir" && zip -q rag-poisoning-submission.zip \
  RAG_Poisoning_Paper.pdf LLM_Usage_Annex.pdf \
  RAG_Poisoning_Slides.pdf README.md)
cp "$package_dir/rag-poisoning-submission.zip" submission/

echo "OK: paper=4 pages, LLM annex=1 page, slides=3 pages"
