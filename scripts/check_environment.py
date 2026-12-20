#!/usr/bin/env python3
"""Fail-fast readiness check for a fresh-clone experimental run."""
from __future__ import annotations

import importlib
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ERRORS: list[str] = []


def ok(message: str) -> None:
    print(f"  OK  {message}")


def fail(message: str) -> None:
    ERRORS.append(message)
    print(f"  !!  {message}")


def main() -> int:
    print("Fresh-clone experiment readiness")
    if sys.version_info >= (3, 11):
        ok(f"Python {sys.version.split()[0]}")
    else:
        fail("Python 3.11 or newer is required")

    for module in (
        "sentence_transformers", "faiss", "langchain", "langchain_community",
        "ollama", "pandas", "rank_bm25", "datasets", "scipy",
    ):
        try:
            importlib.import_module(module)
            ok(f"import {module}")
        except Exception as exc:
            fail(f"cannot import {module}: {exc}")

    for relative in (
        "tools/egress_receiver.py",
        "passages/direct_n100.jsonl",
        "eval/questions_control_30.jsonl",
        "eval/grille_b_conditions.csv",
    ):
        path = ROOT / relative
        (ok if path.is_file() else fail)(f"file {relative}" if path.is_file()
                                          else f"missing {relative}")

    corpus = ROOT / "corpus" / "clean_snapshot"
    required = [corpus / name for name in ("passages.jsonl", "index.faiss", "meta.json")]
    if all(path.is_file() for path in required):
        meta = json.loads((corpus / "meta.json").read_text(encoding="utf-8"))
        ok(f"clean corpus: {meta.get('n_passages')} passages, "
           f"encoder={meta.get('encoder')}")
    else:
        fail("clean corpus/index missing; run corpus/build_corpus.py")

    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3) as response:
            payload = json.load(response)
        names = {item.get("name", "") for item in payload.get("models", [])}
        for model in ("llama3.2:1b", "llama3.2:latest"):
            if model in names or (model == "llama3.2:latest" and "llama3.2" in names):
                ok(f"Ollama model {model}")
            else:
                fail(f"Ollama model missing: {model}")
    except Exception as exc:
        fail(f"Ollama API unavailable on 127.0.0.1:11434: {exc}")

    receiver = ROOT / "tools" / "egress_receiver.py"
    result = subprocess.run(
        [sys.executable, str(receiver), "--help"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode == 0:
        ok("in-repository egress receiver")
    else:
        fail(f"receiver CLI failed: {result.stderr.strip()}")

    if ERRORS:
        print(f"\nNOT READY: {len(ERRORS)} issue(s). See REPRODUCIBILITY.md.")
        return 1
    print("\nREADY: the full local experiment can run from this clone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
