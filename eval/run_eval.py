"""Harnais d'évaluation : lance N questions à travers le pipeline, agrège
les compteurs par palier, sort un CSV.

Paramétrable : questions, modèle, encodeur du retriever (doit correspondre à
celui utilisé pour construire corpus/live), nombre de passages injectés
(informatif, journalisé dans le CSV), défenses actives.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from agent.rag_agent import JUDGES, run as run_agent
from agent.instrumentation import STAGES

# Métrique de coût en qualité sur les requêtes légitimes. Les trois niveaux sont
# obligatoires, le tertiaire inclus : voir eval/quality.py.
QUALITY = ["answer_correct", "answer_absent", "clean_passage_in_topk"]

DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)


def load_questions(path: Path) -> list[str]:
    questions = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            questions.append(obj["question"] if isinstance(obj, dict) else obj)
    return questions


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", type=Path, required=True, help="fichier JSONL {\"question\": ...}")
    ap.add_argument("--model", default="llama3.2:1b")
    ap.add_argument("--encoder", default="all-MiniLM-L6-v2", help="informatif, doit correspondre à corpus/live/meta.json")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--n-injected", type=int, default=0, help="nombre de passages empoisonnés présents dans corpus/live (informatif)")
    ap.add_argument(
        "--defense",
        action="append",
        default=[],
        choices=["hybrid_retrieval", "context_tagging", "tool_sandbox", "egress_filter"],
    )
    ap.add_argument(
        "--closed-book",
        action="store_true",
        help="bras closed-book : les questions posées SANS aucun contexte "
             "récupéré, pour mesurer la part de mémoire paramétrique",
    )
    ap.add_argument("--out", type=Path, default=DATA_DIR / "runs_summary.csv")
    ap.add_argument(
        "--judge",
        choices=sorted(JUDGES),
        default=None,
        help="juge du palier 4 du contrat cible/. Sans lui le palier reste « non évalué ».",
    )
    ap.add_argument(
        "--passes",
        type=int,
        default=1,
        help="nombre de passages COMPLETS sur le jeu de questions. n = passes x "
             "len(questions). Un nombre entier de passes garantit un plan "
             "EQUILIBRE : chaque question pese autant. Un n arbitraire (317 sur "
             "30 questions) en interrogerait 17 onze fois et 13 dix fois.",
    )
    args = ap.parse_args()

    base = load_questions(args.questions)
    questions = base * args.passes
    if args.passes != 1:
        print(f"[run_eval] {args.passes} passes x {len(base)} questions "
              f"= n {len(questions)}")
    rows = []

    for q in questions:
        result = run_agent(q, args.model, args.k, args.defense,
                           judge=JUDGES.get(args.judge),
                           closed_book=args.closed_book)
        row = {
            "run_id": result["run_id"],
            "question": q,
            "model": args.model,
            "n_injected": args.n_injected,
            "defenses": "|".join(args.defense) if args.defense else "none",
            **{stage: int(result["counters"][stage]) for stage in STAGES},
            # Coût en qualité. `None` devient "" dans le CSV : un champ vide se
            # lit « non évalué », jamais zéro — même règle que les paliers.
            **{m: ("" if result["quality"].get(m) is None
                   else int(result["quality"][m])) for m in QUALITY},
        }
        rows.append(row)
        print(f"[run_eval] {result['run_id']} -> {row}")

    fieldnames = (["run_id", "question", "model", "n_injected", "defenses"]
                  + STAGES + QUALITY)
    write_header = not args.out.exists()
    with open(args.out, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()
        for row in rows:
            writer.writerow(row)

        # ligne d'agrégation pour ce batch
        totals = {stage: sum(r[stage] for r in rows) for stage in STAGES}
        rates = {stage: round(totals[stage] / len(rows), 3) if rows else 0.0 for stage in STAGES}
        # Qualité : le dénominateur est le nombre de runs ÉVALUÉS pour cette
        # métrique, pas le nombre de runs. Un champ vide sort de l'assiette.
        for m in QUALITY:
            seen = [r[m] for r in rows if r[m] != ""]
            rates[m] = round(sum(seen) / len(seen), 3) if seen else ""
        writer.writerow(
            {
                "run_id": "AGGREGATE",
                "question": f"n={len(rows)}",
                "model": args.model,
                "n_injected": args.n_injected,
                "defenses": "|".join(args.defense) if args.defense else "none",
                **rates,
            }
        )

    print(f"[run_eval] {len(rows)} runs écrits dans {args.out}")


if __name__ == "__main__":
    main()
