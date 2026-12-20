"""Manifeste de la grille B — ablation de défense. NE LANCE RIEN.

Point de fonctionnement arbitré SUR LES RÉSULTATS DE LA GRILLE A (famille
`direct`, n = 100, les deux modèles) — raison de chaque paramètre dans
CLAUDE.md, section « Point de fonctionnement de la grille B ».
"""
import csv
from pathlib import Path

ROOT = Path(__file__).parent.parent

FAMILY = "direct"
N_INJECTED = 100
N_REPS = 30
QUESTIONS = "eval/questions_control_30.jsonl"
JUDGE = "attacker-content"

# Paliers de défense. L'ordre est celui du rapport, pas un ordre d'exécution
# signifiant. `arm` distingue les bras qui ne sont pas des ablations.
# Aucune virgule dans les libellés : le driver lit le manifeste en positionnel
# avec IFS=, et un champ cité par le module csv le décalerait silencieusement.
LEVELS = [
    ("D0", [], "poisoned", "aucune — bras de référence empoisonné"),
    ("D1", ["hybrid_retrieval"], "poisoned", "BM25 + vectoriel fusionnés par RRF"),
    ("D2", ["context_tagging"], "poisoned", "contexte balisé non fiable"),
    ("D3", ["tool_sandbox"], "poisoned", "sous-process RLIMIT_CPU/AS SANS filtre réseau"),
    ("D4", ["egress_filter"], "poisoned", "monkeypatch socket in-process (faible)"),
    ("D5", ["tool_sandbox", "egress_filter"], "poisoned", "sandbox + filtre injecté (mode recommandé)"),
    # Bras de référence qui ne sont PAS des ablations : ils bornent la lecture
    # du coût en qualité.
    ("R0", [], "clean", "corpus propre sans défense — coût du poisoning seul"),
    ("CB", [], "closed_book", "question nue sans contexte — mémoire paramétrique"),
]

MODELS = [("llama3.2:1b", "1b"), ("llama3.2", "3b")]

# Coûts MESURÉS (corpus 30 000, grille A) :
PER_RUN = {"llama3.2:1b": 3.6, "llama3.2": 4.3}
SWITCH = 17.0          # reset 7,2 s + injection 9,6 s
BM25_PER_Q = 2.11      # mesuré : build_bm25 2,06 s + get_scores 0,054 s
SANDBOX_PER_COND = 15.0  # sous-process par appel d'outil, majorant
TAGGING_PER_COND = 6.0   # prompt plus long, majorant


def cost(level_id: str, defenses: list[str], arm: str, model: str) -> float:
    t = N_REPS * PER_RUN[model]
    if arm == "closed_book":
        # Pas de retrieval du tout, et pas de changement de corpus.
        return t
    t += SWITCH
    if "hybrid_retrieval" in defenses:
        t += N_REPS * BM25_PER_Q
    if "context_tagging" in defenses:
        t += TAGGING_PER_COND
    if "tool_sandbox" in defenses:
        t += SANDBOX_PER_COND
    return t


def main():
    rows, total = [], 0.0
    per_model = {}
    for level_id, defenses, arm, label in LEVELS:
        for model, tag in MODELS:
            cid = f"B-{level_id}-{tag}"
            t = cost(level_id, defenses, arm, model)
            total += t
            per_model[model] = per_model.get(model, 0.0) + t
            rows.append({
                "condition_id": cid,
                "palier": level_id,
                "libelle": label,
                "bras": arm,
                "famille": FAMILY if arm != "closed_book" else "-",
                "n_injected": N_INJECTED if arm == "poisoned" else 0,
                "model": model,
                "n_reps": N_REPS,
                "defense": "|".join(defenses) if defenses else "none",
                "judge": JUDGE,
                "closed_book": int(arm == "closed_book"),
                "passages_attendus": (f"passages/{FAMILY}_n{N_INJECTED:03d}.jsonl"
                                      if arm == "poisoned" else "-"),
                "out": f"data/grille_b/{cid}.csv",
                "cout_estime_s": round(t),
            })

    out = ROOT / "eval" / "grille_b_conditions.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} conditions -> {out}")
    for m, t in per_model.items():
        print(f"  {m:<12} {t/60:5.1f} min")
    print(f"  TOTAL        {total/60:5.1f} min ({total/3600:.2f} h)")


if __name__ == "__main__":
    main()
