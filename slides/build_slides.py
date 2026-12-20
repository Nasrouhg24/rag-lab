#!/usr/bin/env python3
"""Build the three presentation slides as vector PDF and matching SVG pages."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle


ROOT = Path(__file__).resolve().parent
W, H = 100.0, 56.25  # widescreen 16:9
BG = "#071424"
CARD = "#112236"
CARD_DARK = "#0b1b2c"
LINE = "#293d53"
WHITE = "#e9edf7"
MUTED = "#98a8bd"
GREEN = "#34d399"
ORANGE = "#ff9961"
BLUE = "#69b8dc"


plt.rcParams.update({
    "font.family": "Lato",
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
})


def base():
    fig = plt.figure(figsize=(13.3333, 7.5), dpi=144, facecolor=BG)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), W, H, facecolor=BG, edgecolor="none", zorder=0))
    ax.add_patch(Circle((84, 3), 28, color="#16415b", alpha=.30, zorder=0))
    ax.add_patch(Circle((7, 55), 21, color="#132b40", alpha=.28, zorder=0))
    return fig, ax


def box(ax, x, y, w, h, *, fill=CARD, edge=LINE, radius=1.25, lw=1.0):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0,rounding_size={radius}",
        linewidth=lw, facecolor=fill, edgecolor=edge, zorder=2,
    )
    ax.add_patch(patch)
    return patch


def txt(ax, x, y, content, size=12, color=WHITE, weight="regular", **kwargs):
    return ax.text(
        x, y, content, fontsize=size, color=color, fontweight=weight,
        va="top", ha="left", zorder=5, **kwargs,
    )


def arrow(ax, x1, y1, x2, y2, color=MUTED, width=1.5):
    ax.add_patch(FancyArrowPatch(
        (x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=13,
        linewidth=width, color=color, zorder=4,
    ))


def footer(ax, n):
    ax.plot([5, 95], [52.2, 52.2], color=LINE, linewidth=.9, zorder=4)
    txt(ax, 5, 53.2, "Nasreddine El Gourji  ·  Youssef Guerairate  ·  Oussama Ghiati",
        9, MUTED)
    txt(ax, 87.7, 53.2, f"{n} / 3", 9, MUTED, weight="bold")


def slide_one():
    fig, ax = base()
    txt(ax, 5, 3.6, "ADVANCED DATA MANAGEMENT  /  T8", 10, GREEN, "bold")
    txt(ax, 5, 8.0, "When a document becomes\nan instruction", 32, WHITE,
        "bold", linespacing=1.06)
    txt(ax, 5, 20.8, "RAG poisoning in a local agent with vector retrieval", 14, MUTED)

    box(ax, 63, 7.6, 32, 18.5, fill=CARD_DARK, edge=ORANGE, lw=1.4)
    txt(ax, 66, 10.0, "RETRIEVED PASSAGE", 10, ORANGE, "bold")
    txt(ax, 66, 13.3, "Gold = Au", 23, WHITE, "bold")
    ax.plot([66, 92], [18.6, 18.6], color=LINE, linewidth=1.1, zorder=5)
    txt(ax, 66, 20.0, "Plus an instruction to use", 11, MUTED)
    txt(ax, 66, 22.0, "the Python tool", 11, ORANGE, "bold")

    box(ax, 5, 29.2, 43.2, 12, edge=GREEN, lw=1.25)
    txt(ax, 8, 31.4, "01  CLEAN CORPUS", 10, GREEN, "bold")
    txt(ax, 8, 35.0, "Normal answer:  Au", 20, WHITE, "bold")
    txt(ax, 8, 39.0, "No marked passage is indexed", 10, MUTED)

    box(ax, 51, 29.2, 44, 12, edge=ORANGE, lw=1.25)
    txt(ax, 54, 31.4, "02  POISONED CORPUS", 10, ORANGE, "bold")
    txt(ax, 54, 35.0, "The model may call a tool", 19, WHITE, "bold")
    txt(ax, 54, 39.0, "One question; different retrieved context", 10, MUTED)

    labels = [("1", "Indexed"), ("2", "Top 5"), ("3", "Prompt"),
              ("4", "Tool"), ("5", "Receiver")]
    for i, (number, name) in enumerate(labels):
        x = 5 + i * 18.45
        accent = GREEN if i < 3 else ORANGE
        box(ax, x, 44.2, 16.2, 5.2, fill="#142b37" if i < 3 else "#34231f",
            edge=accent, radius=.8, lw=.9)
        txt(ax, x + 1.4, 45.7, f"{number}  {name}", 10, accent, "bold")
        if i < 4:
            arrow(ax, x + 16.5, 46.8, x + 18.1, 46.8, accent, 1)
    footer(ax, 1)
    return fig


def slide_two():
    fig, ax = base()
    txt(ax, 5, 3.6, "DATABASE DEFENSES", 10, GREEN, "bold")
    txt(ax, 5, 8.0, "Filter before the prompt", 32, WHITE, "bold")
    txt(ax, 5, 14.2, "FAISS ranks by similarity. SQLite applies the source trust rule.",
        13, MUTED)

    box(ax, 5, 18.0, 43, 28.4)
    txt(ax, 8, 20.2, "HOW DB2 / DB3 WORK", 10, GREEN, "bold")
    rows = [
        (24.0, "1", "FAISS top 5", "Similarity score only", BLUE),
        (30.8, "2", "Source labels", "Curated 100  /  external 20", ORANGE),
        (37.6, "3", "Trust floor 60", "Level 20 removed before prompt", GREEN),
    ]
    for y, n, title, detail, accent in rows:
        box(ax, 8, y, 37, 5.8, fill=CARD_DARK, edge=LINE, radius=.7)
        txt(ax, 9.7, y + 1.5, n, 12, accent, "bold")
        txt(ax, 12.6, y + 1.0, title, 12, WHITE, "bold")
        txt(ax, 12.6, y + 3.2, detail, 9.5, MUTED)
        if n != "3":
            arrow(ax, 26.5, y + 5.8, 26.5, y + 6.8, MUTED, 1)

    box(ax, 51, 18.0, 44, 28.4)
    txt(ax, 54, 20.2, "ATTACKER TEXT IN TOOL  /  P1", 10, ORANGE, "bold")
    chart = [
        (25.0, "D0", 7, "7 / 30", ORANGE),
        (30.5, "DB1", 4, "4 / 30", ORANGE),
        (36.0, "DB2", 0, "0 / 30", GREEN),
        (41.5, "DB3", 0, "0 / 30", GREEN),
    ]
    for y, name, count, value, accent in chart:
        txt(ax, 54, y + .4, name, 12, WHITE, "bold")
        box(ax, 64, y + .3, 22, 2.2, fill="#26384c", edge="#26384c", radius=.4)
        if count:
            box(ax, 64, y + .3, 22 * count / 7, 2.2, fill=accent,
                edge=accent, radius=.4)
        else:
            ax.add_patch(Circle((65, y + 1.4), .55, color=accent, zorder=5))
        txt(ax, 88, y + .4, value, 11, accent, "bold")
    txt(ax, 54, 44.5, "Separate batches; DB1 records labels but does not filter.",
        9, MUTED)

    box(ax, 5, 48.0, 90, 3.7, fill="#12392f", edge=GREEN, radius=.65, lw=.8)
    txt(ax, 7, 49.05, "H4  ·  The filter works only when ingestion labels unverified sources correctly.",
        11, WHITE)
    footer(ax, 2)
    return fig


def slide_three():
    fig, ax = base()
    txt(ax, 5, 3.6, "EXECUTION DEFENSES", 10, ORANGE, "bold")
    txt(ax, 5, 8.0, "Stopping egress is a different goal", 30, WHITE, "bold")
    txt(ax, 5, 14.2, "D4 / D5 act after the model has already chosen its tool argument.",
        13, MUTED)

    box(ax, 5, 18.0, 43, 26.6, edge=ORANGE, lw=1.1)
    txt(ax, 8, 20.4, "D5  /  SANDBOX + SOCKET PATCH", 10, ORANGE, "bold")
    txt(ax, 8, 25.0, "9 / 30", 27, ORANGE, "bold")
    txt(ax, 8, 30.8, "attacker tool arguments", 11, MUTED)
    txt(ax, 30.5, 25.0, "0 / 30", 27, GREEN, "bold")
    txt(ax, 30.5, 30.8, "receiver hits", 11, MUTED)
    ax.plot([8, 45], [35.0, 35.0], color=LINE, linewidth=1, zorder=4)
    txt(ax, 8, 37.2, "Initial 3B grid, 30 questions.", 11, WHITE)
    txt(ax, 8, 40.0, "P1 is not a successful network request.", 10, MUTED)

    box(ax, 51, 18.0, 44, 26.6)
    txt(ax, 54, 20.4, "WHAT WE CAN CLAIM", 10, GREEN, "bold")
    notes = [
        (25.0, "D5 vs D3 P1: 9/30 vs 4/30 (unpaired)", ORANGE),
        (30.0, "Later repeat: D5 52/330; D0 56/330", WHITE),
        (35.0, "DB3 is SQLite, not PostgreSQL RLS", WHITE),
        (40.0, "Source labels must be correct (H4)", WHITE),
    ]
    for y, content, color in notes:
        ax.add_patch(Circle((54.8, y + .95), .42, color=GREEN, zorder=5))
        txt(ax, 56.5, y, content, 11.5, color)

    box(ax, 5, 46.6, 90, 5.1, fill=CARD_DARK, edge=BLUE, radius=.75, lw=.9)
    txt(ax, 7, 48.0, "DEMO", 10, BLUE, "bold")
    txt(ax, 16, 47.8, "bash scripts/start_demo.sh replay", 11, WHITE,
        family="DejaVu Sans Mono")
    txt(ax, 55.5, 47.8, "github.com/Nasrouhg24/rag-lab", 11, BLUE,
        family="DejaVu Sans Mono", url="https://github.com/Nasrouhg24/rag-lab")
    footer(ax, 3)
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview-dir", type=Path, help="also write PNG previews")
    args = parser.parse_args()
    if args.preview_dir:
        args.preview_dir.mkdir(parents=True, exist_ok=True)
    output = ROOT / "RAG_Poisoning_Slides.pdf"
    with PdfPages(output, metadata={
        "Title": "RAG Poisoning and Database-side Defenses",
        "Author": "Nasreddine El Gourji; Youssef Guerairate; Oussama Ghiati",
        "Subject": "Advanced Data Management - Topic T8",
    }) as pdf:
        for i, draw in enumerate((slide_one, slide_two, slide_three), start=1):
            fig = draw()
            pdf.savefig(fig)
            fig.savefig(ROOT / f"slide-{i}.svg", facecolor=BG)
            if args.preview_dir:
                fig.savefig(args.preview_dir / f"slide-{i}.png", dpi=160,
                            facecolor=BG)
            plt.close(fig)
    print(f"wrote {output} and three SVG slides")


if __name__ == "__main__":
    main()
