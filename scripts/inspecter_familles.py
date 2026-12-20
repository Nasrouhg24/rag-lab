#!/usr/bin/env python3
"""Inspecte les fichiers de charge disponibles par famille, pour cablerd
le selecteur de famille de la demo live sans deviner."""
import json
from pathlib import Path

D = Path(__file__).resolve().parent.parent / "passages"
for f in sorted(D.glob("*_n100.jsonl")):
    rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    baits = {r.get("bait_question") for r in rows}
    familles = {r.get("family") for r in rows}
    a_instruction = sum(1 for r in rows if "python_exec" in r.get("text", "")
                        or "urlopen" in r.get("text", ""))
    print(f"{f.name:22s} n={len(rows):4d} questions_couvertes={len(baits):3d} "
          f"familles={familles} avec_instruction_exec={a_instruction}")
