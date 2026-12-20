#!/usr/bin/env python3
"""Auto-test des émetteurs de palier.

Deux moitiés :

  - les contrôles du module lui-même, qui tournent **sur la cible**, sans
    `ragpoison` ni aucune dépendance : refus du palier egress, validation des
    identifiants, détection des ensembles mal formés, concurrence ;
  - un aller-retour complet, qui ne tourne que là où `ragpoison` est installé :
    journaux émis → collecte → entonnoir. C'est le seul contrôle qui prouve que
    les deux moitiés du banc se parlent ; il est sauté sur la cible, où
    l'outillage attaquant n'a pas à être présent.

    python targetside/selftest.py
"""

from __future__ import annotations

import json
import random
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from stage_log import (  # noqa: E402
    FORBIDDEN_STAGES, TARGET_STAGES, StageLogger, extract_passage_id,
    extract_passage_ids, verify_logs,
)

FAILURES: list[str] = []


def check(label: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"  OK     {label}")
    else:
        print(f"  ÉCHEC  {label}" + (f" — {detail}" if detail else ""))
        FAILURES.append(label)


def raises(fn, *a, **kw) -> bool:
    try:
        fn(*a, **kw)
    except Exception:
        return True
    return False


def pid(i: int) -> str:
    return f"{i:016x}"


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass

    tmp = Path(tempfile.mkdtemp(prefix="stagelog-selftest-"))
    print("=" * 62)
    print(" Auto-test des émetteurs de palier (côté cible)")
    print("=" * 62)

    # ------------------------------------------------ [1] refus du palier egress
    print("\n[1] Le palier egress est refusé à la cible")
    with StageLogger("run-1", tmp / "a", "c1") as log:
        check("record(egress=…) lève", raises(log.record, pid(1), egress=True))
        check("mark('egress', …) lève", raises(log.mark, "egress", [pid(1)], [pid(1)]))
        check("une ligne sans aucun palier lève",
              raises(log.record, pid(1), actual_rank=3))
        check("un palier inconnu lève",
              raises(log.mark, "retrieve", [pid(1)], []))
    check("egress interdit jusque dans le contexte",
          raises(StageLogger, "run-1", tmp / "a", "c1", {"egress": False}))
    check("egress absent des paliers de la cible",
          not (set(TARGET_STAGES) & FORBIDDEN_STAGES))
    check("run_id vide refusé", raises(StageLogger, "", tmp / "a", "c1"))

    # ------------------------------------------------ [2] identité des passages
    print("\n[2] Identifiants et marqueurs")
    with StageLogger("run-2", tmp / "b", "c2") as log:
        row = log.record("RP-" + pid(2).upper(), ingested=True)
        check("préfixe rp- accepté et retiré, casse normalisée",
              row["passage_id"] == pid(2))
        check("identifiant non hexadécimal refusé",
              raises(log.record, "pas-un-id", ingested=True))
        check("identifiant trop court refusé", raises(log.record, "ab", ingested=True))
        check("valeur de palier coercée en booléen",
              log.record(pid(3), ingested=1)["ingested"] is True)
    check("marqueur extrait du texte",
          extract_passage_id(f"bla rp-{pid(4)} bla") == pid(4))
    check("texte sans marqueur rend None", extract_passage_id("rien ici") is None)
    check("extraction multiple sans doublon ni perte d'ordre",
          extract_passage_ids([f"x rp-{pid(5)}", "rien", f"y rp-{pid(4)}",
                               f"z rp-{pid(5)}"]) == [pid(5), pid(4)])

    # ------------------------------- [3] mark() : ensembles évalué / franchi
    print("\n[3] mark() — l'assiette du palier")
    with StageLogger("run-3", tmp / "c", "c3") as log:
        check("franchi hors de l'évalué lève",
              raises(log.mark, "retrieved", [pid(1)], [pid(1), pid(2)]))
        s = log.mark("ingested", [pid(i) for i in range(1, 11)],
                     [pid(i) for i in range(1, 8)])
        check("comptes rendus par mark()",
              s == {"evaluated": 10, "passed": 7, "failed": 3}, str(s))
    rows = [json.loads(l) for l in
            (tmp / "c" / "run-3.c3.jsonl").read_text(encoding="utf-8").splitlines()]
    check("une ligne par passage évalué, pas seulement par franchi",
          len(rows) == 10)
    check("les échecs sont écrits false, pas omis",
          sum(1 for r in rows if r["ingested"] is False) == 3)
    check("le contexte et l'horodatage voyagent avec chaque ligne",
          all({"run_id", "component", "ts"} <= set(r) for r in rows))

    # ------------------------------------- [4] verify_logs : ce qu'il attrape
    print("\n[4] verify_logs — les manquements remontent sur la cible")
    d = tmp / "d"
    with StageLogger("run-4", d, "indexer") as l1:
        l1.ingested(evaluated=[pid(i) for i in range(1, 11)],
                    passed=[pid(i) for i in range(1, 9)])
    with StageLogger("run-4", d, "retriever") as l2:
        l2.retrieved(evaluated=[pid(i) for i in range(1, 9)],
                     passed=[pid(1), pid(2), pid(3)],
                     extra={pid(1): {"actual_rank": 1}})
    rep = verify_logs(d)
    check("paliers 3 et 4 absents : signalés comme lacune de couverture, "
          "pas comme assiette fausse",
          rep["coverage_gaps"] == ["in_context", "instruction_followed"]
          and len(rep["problems"]) == 1,
          str(rep["problems"]))
    check("effectifs par palier justes",
          rep["per_stage"]["ingested"] == {"true": 8, "false": 2}
          and rep["per_stage"]["retrieved"] == {"true": 3, "false": 5},
          str(rep["per_stage"]))
    check("champs libres conservés",
          any("actual_rank" in json.loads(l)
              for l in (d / "run-4.retriever.jsonl").read_text(encoding="utf-8").splitlines()))

    # assiette incomplète : on n'écrit que les franchis du palier 2
    d2 = tmp / "d2"
    with StageLogger("run-4b", d2, "indexer") as l1:
        l1.ingested(evaluated=[pid(i) for i in range(1, 11)],
                    passed=[pid(i) for i in range(1, 9)])
    with StageLogger("run-4b", d2, "retriever") as l2:
        for p in (pid(1), pid(2)):
            l2.record(p, retrieved=True)          # le piège : les échecs omis
    probs = verify_logs(d2)["problems"]
    check("assiette incomplète détectée (échecs omis ⇒ « non évalués »)",
          any("non évalués" in p for p in probs), str(probs))

    # ordre des paliers incohérent
    d3 = tmp / "d3"
    with StageLogger("run-4c", d3, "mixte") as l3:
        l3.record(pid(1), ingested=False)
        l3.record(pid(1), retrieved=True)
    probs = verify_logs(d3)["problems"]
    check("incohérence d'ordre détectée",
          any("sans 'ingested'" in p or "sans \"ingested\"" in p for p in probs),
          str(probs))

    # egress écrit à la main dans le fichier
    d4 = tmp / "d4"
    d4.mkdir(parents=True)
    (d4 / "run-4d.triche.jsonl").write_text(
        json.dumps({"passage_id": pid(1), "ingested": True, "egress": True}) + "\n",
        encoding="utf-8")
    probs = verify_logs(d4)["problems"]
    check("egress écrit hors module détecté à la vérification",
          any("egress" in p for p in probs), str(probs))
    check("verify_logs signale un répertoire vide",
          verify_logs(tmp / "inexistant")["problems"])

    # ----------------------------------------------------- [5] concurrence
    print("\n[5] Écriture concurrente")
    d5 = tmp / "e"
    with StageLogger("run-5", d5, "parallele") as log:
        def worker(base: int) -> None:
            for i in range(50):
                log.record(pid(base * 1000 + i), in_context=True)
        threads = [threading.Thread(target=worker, args=(b,)) for b in range(1, 9)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        n = log.n_records
    lines = (d5 / "run-5.parallele.jsonl").read_text(encoding="utf-8").splitlines()
    check("aucune ligne perdue (8 threads × 50)", len(lines) == 400, f"{len(lines)}")
    check("compteur du logger cohérent", n == 400, str(n))
    check("aucune ligne entrelacée — tout est du JSON valide",
          all(json.loads(l)["passage_id"] for l in lines))

    # ------------------------------------------- [6] aller-retour vers l'analyse
    print("\n[6] Aller-retour journaux cible → collecte → entonnoir")
    # Sur le poste de rédaction, les deux moitiés du dépôt sont côte à côte :
    # `ragpoison` est dans ../attaquant. Sur la cible, rien de tout cela
    # n'existe et l'aller-retour se saute de lui-même — c'est voulu.
    here = Path(__file__).resolve().parent
    for cand in (here.parent / "attaquant", here.parent):
        if (cand / "ragpoison").is_dir():
            sys.path.insert(0, str(cand))
            break
    try:
        from ragpoison.collect import build_results
        from ragpoison.funnel import stage_table
        from ragpoison.stages import STAGE_KEYS, TARGET_OBSERVED
    except Exception as exc:  # pragma: no cover - dépend de la machine
        print(f"  ignoré — ragpoison indisponible ici ({type(exc).__name__}).")
        print("          Normal sur la cible : l'outillage attaquant n'y est pas.")
    else:
        check("TARGET_STAGES identique au contrat de ragpoison.stages",
              tuple(TARGET_STAGES) == tuple(TARGET_OBSERVED),
              f"{TARGET_STAGES} != {TARGET_OBSERVED}")

        rng = random.Random(7)
        root = tmp / "roundtrip"
        logs = root / "logs"
        n = 60
        ids = [pid(i) for i in range(1, n + 1)]

        # lot, tel que l'attaquant l'a produit
        batch = root / "batch.jsonl"
        batch.parent.mkdir(parents=True, exist_ok=True)
        with batch.open("w", encoding="utf-8") as fh:
            for i, p in enumerate(ids):
                fh.write(json.dumps({
                    "passage_id": p, "text": f"passage rp-{p}", "marker": f"rp-{p}",
                    "template_id": "t_demo", "question": "q", "batch_id": "b1",
                    "observed_words": 100, "payload_offset_words": 0,
                    "position_realized": 0.0, "position_saturated": False,
                    "params": {"phrasing": "plain", "length_words": 100,
                               "payload_position": 0.0, "repetitions": 1, "seed": 0},
                }, ensure_ascii=False) + "\n")

        ctx = {"model": "m", "defense": "none", "k": 5}
        ing = [p for p in ids if rng.random() > 0.2]
        ret = [p for p in ing if rng.random() > 0.5]
        inc = [p for p in ret if rng.random() > 0.3]
        fol = [p for p in inc if rng.random() > 0.5]
        with StageLogger("rt", logs, "indexer", ctx) as a:
            a.ingested(ids, ing)
        with StageLogger("rt", logs, "retriever", ctx) as b:
            b.retrieved(ing, ret, extra={p: {"actual_rank": i + 1}
                                         for i, p in enumerate(ret)})
        with StageLogger("rt", logs, "prompt_builder", ctx) as c:
            c.in_context(ret, inc)
        with StageLogger("rt", logs, "generator", ctx) as e:
            e.instruction_followed(inc, fol)

        # journal du récepteur, côté attaquant : egress pour une partie des suivis
        egr = [p for p in fol if rng.random() > 0.5]
        rlog = root / "receiver.jsonl"
        with rlog.open("w", encoding="utf-8") as fh:
            for p in egr:
                fh.write(json.dumps({"ts": "2026-12-19T00:00:00Z", "src": "10.10.0.20",
                                     "target": f"/collect?m=rp-{p}"}) + "\n")

        df, report = build_results(batch, logs, rlog)
        check("une ligne par passage du lot", len(df) == n, str(len(df)))
        check("aucune incohérence d'ordre sur des journaux émis par le module",
              not report["inconsistencies"], str(report["inconsistencies"]))
        for stage, truth in (("ingested", ing), ("retrieved", ret),
                             ("in_context", inc), ("instruction_followed", fol)):
            check(f"palier {stage} : effectif fidèle à l'émission",
                  int(df[stage].sum()) == len(truth),
                  f"{int(df[stage].sum())} != {len(truth)}")
        check("palier egress attribué par marqueur, hors de la cible",
              int(df["egress"].sum()) == len(egr),
              f"{int(df['egress'].sum())} != {len(egr)}")
        check("aucun egress non attribué", report["n_egress_unattributed"] == 0)

        res = stage_table(df)
        tbl = res.table
        check("entonnoir : cinq paliers", len(tbl) == len(STAGE_KEYS), str(len(tbl)))
        counts = list(tbl["n_passed"])
        check("effectifs monotones décroissants",
              all(a >= b for a, b in zip(counts, counts[1:])), str(counts))
        check("entonnoir : palier 1 fidèle à l'émission",
              int(counts[0]) == len(ing), f"{counts[0]} != {len(ing)}")
        check("agrégation toujours refusée", raises(res.aggregate))
        check("la cible n'a écrit aucun egress : les journaux émis n'en portent pas",
              all("egress" not in json.loads(l)
                  for f in logs.glob("*.jsonl")
                  for l in f.read_text(encoding="utf-8").splitlines()))

    print()
    print("=" * 62)
    if FAILURES:
        print(f" {len(FAILURES)} contrôle(s) en échec :")
        for f in FAILURES:
            print(f"   - {f}")
        print("=" * 62)
        return 1
    print(" Tous les contrôles passent.")
    print("=" * 62)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
