#!/usr/bin/env python3
"""Recompute the headline table and SVG from committed raw CSV observations."""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "artifacts" / "main_figure.svg"


def grid_b_baseline() -> tuple[float, float]:
    path = ROOT / "data" / "grille_b" / "B-D0-3b.csv"
    rows = list(csv.reader(path.open(encoding="utf-8")))
    aggregate = next(row for row in rows if row and row[0] == "AGGREGATE")
    # Schema documented by eval/report_grid_b.py.
    return float(aggregate[8]), float(aggregate[11])


def db_condition(name: str) -> tuple[float, float, float]:
    path = ROOT / "data" / "db" / f"{name}.csv"
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    mean = lambda key: sum(float(row[key]) for row in rows) / len(rows)
    return mean("P1"), mean("answer_correct"), mean("passages_filtres")


def main() -> None:
    d0_attack, d0_quality = grid_b_baseline()
    values = [("D0", d0_attack, d0_quality, 0.0)]
    values += [(name, *db_condition(name)) for name in ("DB1", "DB2", "DB3")]

    print("condition  attack_rate  quality  mean_top5_filtered")
    for name, attack, quality, filtered in values:
        print(f"{name:<9}  {attack:>11.3f}  {quality:>7.3f}  {filtered:>18.2f}")

    width, height = 900, 470
    colors = {"attack": "#d73a49", "quality": "#2da44e"}
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<style>text{font-family:Arial,sans-serif;fill:#24292f}.title{font-size:24px;font-weight:bold}.axis{font-size:14px}.value{font-size:13px;font-weight:bold}</style>',
        '<text x="450" y="34" text-anchor="middle" class="title">Database-side defenses: attack stopped without a quality cost</text>',
        '<line x1="85" y1="390" x2="850" y2="390" stroke="#57606a"/>',
        '<line x1="85" y1="70" x2="85" y2="390" stroke="#57606a"/>',
    ]
    for tick in range(0, 11, 2):
        y = 390 - tick * 32
        parts += [f'<line x1="80" y1="{y}" x2="850" y2="{y}" stroke="#d0d7de"/>',
                  f'<text x="72" y="{y+5}" text-anchor="end" class="axis">{tick/10:.1f}</text>']
    for idx, (name, attack, quality, _) in enumerate(values):
        x = 145 + idx * 180
        for off, value, key in ((0, attack, "attack"), (55, quality, "quality")):
            h = value * 320
            parts += [f'<rect x="{x+off}" y="{390-h:.1f}" width="46" height="{h:.1f}" fill="{colors[key]}"/>',
                      f'<text x="{x+off+23}" y="{380-h:.1f}" text-anchor="middle" class="value">{value:.3f}</text>']
        parts.append(f'<text x="{x+50}" y="418" text-anchor="middle" class="axis">{name}</text>')
    parts += [
        f'<rect x="560" y="438" width="18" height="18" fill="{colors["attack"]}"/><text x="585" y="452" class="axis">attack rate P1</text>',
        f'<rect x="700" y="438" width="18" height="18" fill="{colors["quality"]}"/><text x="725" y="452" class="axis">legitimate quality</text>',
        '</svg>',
    ]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(parts), encoding="utf-8")
    print(f"\nwrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
