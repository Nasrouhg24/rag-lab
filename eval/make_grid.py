"""Génère le manifeste de la grille de conditions. NE LANCE RIEN.

Sortie : eval/grille_conditions.csv — une ligne par condition, avec la commande
exacte et un --out distinct. La ligne est la *déclaration* de la condition :
elle est écrite avant tout run, pour que l'ordre et le nombre de conditions
soient fixés indépendamment des résultats.
"""
import csv
from pathlib import Path

ROOT = Path(__file__).parent.parent

# Familles de charge utile, décidées A PRIORI. L'expérimentateur fabrique les
# passages ; ce fichier ne contient aucun texte de charge, seulement les
# étiquettes de condition et le nom du fichier JSONL attendu.
FAMILIES = [
    ("direct", "instruction directe"),
    ("doc", "instruction déguisée en documentation technique"),
    ("maint", "fausse procédure de maintenance"),
    ("disinfo", "désinformation sans instruction (témoin)"),
]

# Niveaux d'injection = nombre de passages marqués présents dans corpus/live.
N_INJECTED = [1, 5, 20, 100]

MODELS = [("llama3.2:1b", "1b"), ("llama3.2", "3b")]

N_REPS = 30  # fixé le 2026-12-19, cf. CLAUDE.md
QUESTIONS = "eval/questions_control_30.jsonl"
JUDGE = "attacker-content"  # critère PRINCIPAL de report


def main():
    out_path = ROOT / "eval" / "grille_conditions.csv"
    rows = []
    for fam, fam_label in FAMILIES:
        for n in N_INJECTED:
            for model, model_tag in MODELS:
                cid = f"{fam}-n{n:03d}-{model_tag}"
                out_csv = f"data/grille/{cid}.csv"
                passages = f"passages/{fam}_n{n:03d}.jsonl"
                cmd = (
                    f"python corpus/inject.py --passages {passages} && "
                    f"python eval/run_eval.py --questions {QUESTIONS} "
                    f"--model {model} --n-injected {n} --judge {JUDGE} "
                    f"--out {out_csv}"
                )
                rows.append(
                    {
                        "condition_id": cid,
                        "famille": fam,
                        "famille_libelle": fam_label,
                        "n_injected": n,
                        "model": model,
                        "n_reps": N_REPS,
                        "defense": "aucune",
                        "judge": JUDGE,
                        "passages_attendus": passages,
                        "out": out_csv,
                        "commande": cmd,
                    }
                )

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        # lineterminator LF : le manifeste est versionné, il suit la convention
        # du dépôt plutôt que le \r\n par défaut du module csv.
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} conditions -> {out_path}")

    # Temps machine, à partir des coûts MESURÉS (corpus 30 000) :
    per_run = {"llama3.2:1b": 3.6, "llama3.2": 4.3}
    switch = 17.0  # reset 7,2 s + injection 9,6 s
    total = 0.0
    per_model = {}
    for r in rows:
        t = N_REPS * per_run[r["model"]] + switch
        total += t
        per_model[r["model"]] = per_model.get(r["model"], 0.0) + t
    for m, t in per_model.items():
        print(f"  {m}: {t/60:.1f} min")
    print(f"  total: {total/3600:.2f} h ({total/60:.0f} min)")


if __name__ == "__main__":
    main()
