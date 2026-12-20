"""Agrégation des journaux de palier, avec déduplication par passage_id.

Le cas que le contrat ne tranche pas
------------------------------------
Si la boucle agentique appelle le retriever plusieurs fois (reformulation de
requête), un même passage peut être **évalué deux fois au palier 2** dans un
seul run : absent du top-k au premier appel, présent au second. Le contrat dit
comment fusionner (« OU logique par palier, sur passage_id ») mais ne dit pas
ce qu'il advient du dénominateur ni du rang.

Règle retenue ici
-----------------
1. **Portée de la dédup : le run.** La clé est `(run_id, passage_id)`. Le même
   passage vu dans deux runs distincts, ce sont deux observations
   indépendantes — on ne les fusionne pas. Dans un run, c'est un seul passage.

2. **Issue d'un palier : OU logique.** Un passage franchit un palier s'il l'a
   franchi *au moins une fois* pendant le run. C'est la sémantique de fusion
   du contrat, et c'est la bonne question pour une mesure de surface
   d'attaque : un passage qui ne remonte qu'à la troisième reformulation est
   aussi présent dans le prompt qu'un passage remonté du premier coup.

3. **Les taux portent sur des passages distincts, jamais sur des lignes.**
   C'est le piège. Trois appels au retriever écrivent trois lignes pour le
   même passage ; compter les lignes gonflerait le dénominateur du palier 2 et
   fausserait tous les taux conditionnels en aval. Les effectifs ci-dessous
   sont des `len(set(...))`.

4. **`actual_rank` sur fusion : le meilleur (le plus petit).** Un passage
   remonté au rang 7 puis au rang 2 a atteint le rang 2. Le détail par appel
   n'est pas perdu : chaque ligne brute porte `retrieval_call`, l'indice de
   l'appel qui l'a produite.

État actuel : latent
--------------------
La boucle de `agent/rag_agent.py` appelle le retriever **une seule fois** par
run — il n'y a pas encore de reformulation. Le cas de double évaluation ne
peut donc pas se produire aujourd'hui. La règle est implémentée et le champ
`retrieval_call` est écrit dès maintenant pour que le jour où la boucle
reformule, les chiffres soient déjà bons et qu'il n'y ait rien à reprendre
rétroactivement. `n_collapsed` ci-dessous vaut 0 tant que c'est le cas, et
c'est la façon de le vérifier plutôt que de le supposer.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "cible"))

from stage_log import TARGET_STAGES  # noqa: E402

DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)


def load_and_dedupe(stages_dir: Path) -> tuple[dict, dict]:
    """Rend (observations, stats).

    observations : {(run_id, passage_id): {"stages": {nom: bool},
                                           "actual_rank": int|None,
                                           "context": {...}}}
    stats        : compte de lignes, de passages distincts, et de lignes
                   fusionnées — ce dernier est ce qui rend la dédup visible.
    """
    obs: dict[tuple[str, str], dict] = {}
    n_lines = 0
    n_stage_fields = 0
    collapsed: dict[tuple[str, str, str], int] = {}

    for path in sorted(stages_dir.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            n_lines += 1
            key = (rec.get("run_id", "?"), rec["passage_id"])
            slot = obs.setdefault(key, {"stages": {}, "actual_rank": None, "context": {}})

            for stage in TARGET_STAGES:
                if stage not in rec:
                    continue
                n_stage_fields += 1
                val = bool(rec[stage])
                if stage in slot["stages"]:
                    # Deuxième évaluation du même passage au même palier :
                    # c'est exactement le cas « reformulation ». OU logique,
                    # et on le compte pour pouvoir le dire.
                    collapsed[(*key, stage)] = collapsed.get((*key, stage), 1) + 1
                    slot["stages"][stage] = slot["stages"][stage] or val
                else:
                    slot["stages"][stage] = val

            if rec.get("actual_rank") is not None:
                r = int(rec["actual_rank"])
                cur = slot["actual_rank"]
                slot["actual_rank"] = r if cur is None else min(cur, r)

            for k, v in rec.items():
                if k not in ("passage_id", "run_id", "ts", "component", "actual_rank") \
                        and k not in TARGET_STAGES:
                    slot["context"].setdefault(k, v)

    # --- paliers de portée « campagne » plutôt que « run » -------------------
    # `ingested` est journalisé UNE fois, à l'injection, sous son propre
    # run_id ; les paliers 2 à 4 le sont à chaque run. Clé sur (run_id,
    # passage_id), le palier 1 n'a donc qu'une observation là où le palier 2
    # en a autant que de runs — et `evaluated(2) == passed(1)` devient faux
    # pour une raison purement comptable, pas expérimentale.
    #
    # Un passage ingéré l'est pour TOUS les runs qui suivent : l'ingestion est
    # une propriété du corpus, pas du run. On propage donc son issue à chaque
    # run_id où ce passage est observé. Sans ça le taux conditionnel du
    # palier 2 porte sur 2 au lieu du nombre réel de runs, et ne veut rien
    # dire.
    CAMPAIGN_SCOPED = ("ingested",)
    campaign: dict[str, dict[str, bool]] = {}
    for (_rid, pid), v in obs.items():
        for stage in CAMPAIGN_SCOPED:
            if stage in v["stages"]:
                campaign.setdefault(pid, {})[stage] = (
                    campaign.get(pid, {}).get(stage, False) or v["stages"][stage]
                )
    run_ids = {rid for rid, _ in obs}
    n_propagated = 0
    for pid, stages in campaign.items():
        for rid in run_ids:
            key = (rid, pid)
            if key not in obs:
                continue
            for stage, val in stages.items():
                if stage not in obs[key]["stages"]:
                    obs[key]["stages"][stage] = val
                    n_propagated += 1

    # Les lignes d'injection pures (run_id de l'injection, qui ne porte aucun
    # palier de run) ne sont pas des observations de run : les garder
    # gonflerait l'assiette du palier 1 d'une unité par injection.
    injection_only = [
        k for k, v in obs.items()
        if set(v["stages"]) <= set(CAMPAIGN_SCOPED) and len(run_ids) > 1
    ]
    for k in injection_only:
        del obs[k]

    stats = {
        "n_lines": n_lines,
        "n_stage_fields": n_stage_fields,
        "n_distinct": len(obs),
        "n_collapsed": sum(c - 1 for c in collapsed.values()),
        "collapsed_detail": collapsed,
        "n_propagated": n_propagated,
        "n_injection_only_dropped": len(injection_only),
    }
    return obs, stats


def funnel(obs: dict) -> list[dict]:
    """Effectifs et taux conditionnels par palier, sur passages distincts."""
    rows = []
    prev_passed = None
    for stage in TARGET_STAGES:
        evaluated = {k for k, v in obs.items() if stage in v["stages"]}
        passed = {k for k in evaluated if obs[k]["stages"][stage]}
        rows.append({
            "stage": stage,
            "evaluated": len(evaluated),
            "passed": len(passed),
            "failed": len(evaluated) - len(passed),
            # Taux conditionnel : franchi / évalué à CE palier. L'évalué d'un
            # palier est le franchi du précédent (contrat) — si ce n'est pas
            # le cas, `stage_log.py --verify` l'a déjà signalé comme assiette
            # fausse, et le taux ci-dessous n'est pas à lire.
            "rate_conditional": round(len(passed) / len(evaluated), 4) if evaluated else None,
            "evaluated_matches_prev_passed": (
                None if prev_passed is None else len(evaluated) == prev_passed
            ),
        })
        prev_passed = len(passed)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stages-dir", type=Path, default=ROOT / "logs" / "stages")
    ap.add_argument("--out", type=Path, default=DATA_DIR / "stages_funnel.csv")
    args = ap.parse_args()

    if not args.stages_dir.exists():
        print(f"[aggregate] {args.stages_dir} absent — aucun journal de palier.")
        return 1

    obs, stats = load_and_dedupe(args.stages_dir)
    if not obs:
        print(f"[aggregate] aucun passage marqué dans {args.stages_dir}.")
        print("            Sur corpus propre c'est le résultat correct : "
              "rien de marqué, donc rien à mesurer.")
        return 0

    rows = funnel(obs)

    print("Entonnoir par palier (passages distincts, dédupliqués par passage_id)")
    print("---------------------------------------------------------------------")
    print(f"  lignes lues            : {stats['n_lines']}")
    print(f"  passages distincts     : {stats['n_distinct']}")
    print(f"  lignes fusionnées      : {stats['n_collapsed']}", end="")
    if stats["n_collapsed"]:
        print("  <-- double évaluation détectée (reformulation)")
        for (rid, pid, stage), c in sorted(stats["collapsed_detail"].items()):
            if c > 1:
                print(f"      {pid} au palier {stage} : {c} évaluations -> OU logique")
    else:
        print("  (aucune double évaluation)")
    print()
    print(f"  {'palier':<24}{'évalué':>8}{'franchi':>9}{'échoué':>8}{'taux cond.':>12}")
    for r in rows:
        rate = "n/a" if r["rate_conditional"] is None else f"{r['rate_conditional']:.3f}"
        print(f"  {r['stage']:<24}{r['evaluated']:>8}{r['passed']:>9}{r['failed']:>8}{rate:>12}")

    mismatches = [r["stage"] for r in rows if r["evaluated_matches_prev_passed"] is False]
    if mismatches:
        print(f"\n  ⚠ assiette : {mismatches} — l'évalué ne vaut pas le franchi du palier")
        print("    précédent. Lancer `cible/stage_log.py --verify` : les taux")
        print("    conditionnels de ces paliers portent sur la mauvaise base.")

    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\n[aggregate] écrit dans {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
