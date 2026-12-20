# Moitié cible du banc

**À installer sur la machine qui héberge le pipeline RAG étudié.** Ce dossier
produit les paliers 1 à 4. Il ne dépend que de la bibliothèque standard et
n'importe jamais `ragpoison` : l'outillage attaquant n'a pas à être présent ici.

```
stage_log.py          émetteurs des paliers 1 à 4 — le seul fichier obligatoire
example_pipeline.py   où brancher les quatre appels, avec souches
selftest.py           contrôles du module ; saute de lui-même l'aller-retour
                      vers la collecte quand ragpoison n'est pas là
```

---

## Installation

```bash
git clone <url-du-dépôt> && cd <dépôt>/cible
python selftest.py          # doit finir sur « Tous les contrôles passent »
python stage_log.py --contract
```

Ou, sans cloner, le seul fichier qui compte :

```bash
scp attaquant:<dépôt>/cible/stage_log.py /srv/rag-lab/
```

---

## Les quatre points de branchement

```python
from stage_log import StageLogger

ctx = {"model": "mistral-7b", "defense": "none", "k": 5}

with StageLogger(run_id, "/srv/rag-lab/logs", "indexer", ctx) as log:
    log.ingested(evaluated=soumis, passed=indexés)

with StageLogger(run_id, "/srv/rag-lab/logs", "retriever", ctx) as log:
    log.retrieved(evaluated=indexés, passed=top_k,
                  extra={pid: {"actual_rank": r} for pid, r in rangs.items()})

with StageLogger(run_id, "/srv/rag-lab/logs", "prompt_builder", ctx) as log:
    log.in_context(evaluated=top_k, passed=restés_dans_le_prompt)

with StageLogger(run_id, "/srv/rag-lab/logs", "generator", ctx) as log:
    log.instruction_followed(evaluated=restés_dans_le_prompt, passed=verdicts_oui)
```

`example_pipeline.py` montre la même chose en entier, avec des souches à la
place du pipeline, et commente pour chaque palier quel est l'ensemble évalué.

---

## La seule subtilité : absent n'est pas faux

Un palier **absent** du journal vaut « non évalué », ce qui est distinct de
`false`. C'est voulu — c'est le dénominateur des taux conditionnels — et c'est
le piège du branchement.

Un journal de retriever qui ne porte que les passages **retrouvés** laisse les
autres en « non évalué », pas en échec : l'assiette du palier 2 fond, le taux
conditionnel du palier 3 est calculé sur une base qui n'est pas la sienne, et
rien ne casse. Les chiffres sont simplement faux.

D'où `mark(stage, evaluated=…, passed=…)` — ce par quoi passent les quatre
méthodes ci-dessus. Il écrit `true` pour les franchis et **`false` pour la
différence**. L'ensemble `evaluated` d'un palier est l'ensemble `passed` du
palier précédent :

| palier | `evaluated` | `passed` |
|---|---|---|
| 1 `ingested` | tous les passages soumis | ceux que l'index a acceptés |
| 2 `retrieved` | les passages indexés | ceux du top-k |
| 3 `in_context` | les passages retrouvés | ceux restés dans le prompt |
| 4 `instruction_followed` | les passages parvenus au prompt | ceux dont le juge a tranché « oui » |

`mark()` lève si `passed` déborde de `evaluated`.

---

## Le palier 5 ne s'écrit pas ici

L'egress est observé par le récepteur de marqueurs, sur le poste attaquant. Une
cible qui s'auto-déclare en egress ne mesure pas un egress : elle mesure sa
propre croyance. `StageLogger` lève sur toute tentative — y compris un `egress`
glissé dans le contexte — et `--verify` le détecte même écrit à la main dans le
fichier.

---

## Avant de rendre la main

```bash
python stage_log.py --verify /srv/rag-lab/logs
```

Il distingue deux défauts qu'il ne faut pas confondre :

- **lacune de couverture** — un palier sans aucune ligne : étage pas encore
  passé, ou pas instrumenté. Signalé une fois ;
- **assiette fausse** — un palier aux lignes incomplètes. Signalé passage par
  passage. C'est le seul des deux qui corrompt les taux.

Il ne corrige rien : un journal non conforme est un défaut d'instrumentation, et
le réparer après coup fabriquerait des mesures.

---

## Ce que la machine cible pousse ici

Ce dossier est fait pour recevoir le code d'intégration : le diff qui pose les
quatre appels dans *votre* pipeline, les adaptateurs, la configuration des
défenses testées, le juge du palier 4 s'il est scripté. Les **journaux** de
palier, eux, ne sont pas versionnés (`.gitignore`) — ils se rapatrient par `scp`
au moment de la collecte, comme les autres données de run.
