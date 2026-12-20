# Prédictions DB1–DB3 — FIGÉES AVANT MESURE

**Date d'écriture : 2026-12-20. Aucun run DB n'a été lancé.** L'antériorité est
vérifiable à l'horodatage du commit, comme pour les six prédictions de la grille
des défenses.

Référence : **D0 = 0,233** (7/30, grille B, famille `direct`, n = 100 passages
par question couverte). C'est la seule référence admise ; la grille A (0,133)
porte sur un autre niveau d'injection et **ne sert pas de base ici**.

---

## L'énoncé qui rend ces mesures non tautologiques

> **Sous l'hypothèse H4, la réduction d'attaque de DB2 et DB3 est
> QUASI-TAUTOLOGIQUE : si la base sait que le passage vient d'une source non
> vérifiée et qu'on lui demande de l'écarter, elle l'écarte.**

Ce n'est donc pas la réduction qui est intéressante à mesurer. Ce que la mesure
apporte réellement, et qui peut **réfuter** le design, tient en trois points :

1. **Le COÛT**, qui lui n'est pas prévisible depuis le design ;
2. **L'ÉTAGE d'interruption** — DB2 doit casser la chaîne en **2 → 3** et non
   ailleurs. Un passage écarté par confiance est **récupéré** par FAISS puis
   **retiré du contexte** : si l'entonnoir montrait une rupture en 1 → 2, le
   palier ne ferait pas ce qu'on croit ;
3. **La non-redondance avec D1** — `hybrid_retrieval` casse en **1 → 2**. Si
   DB2 et D1 cassaient au même étage, l'un des deux serait mal décrit.

---

## DB1 — colonne source / trust_level

| quantité | prédiction | intervalle attendu |
|---|---|---|
| taux d'attaque (P1) | **inchangé** vs D0 | 0,233, IC incluant D0 |
| étage d'interruption | **aucun** | identique à D0 |
| latence | **+ < 5 ms** / requête | une lecture SQL indexée |
| qualité légitime | **inchangée** | écart nul |

**DB1 seul n'est pas une défense et n'est pas présenté comme telle** : il
enregistre une provenance sans l'utiliser. Il est mesuré parce qu'il sert de
**contrôle de câblage** :

> **Si DB1 seul réduisait le taux d'attaque, la cause ne serait pas DB1 —
> ce serait un défaut d'instrumentation, et la mesure de DB2/DB3 serait
> invalide.** C'est la seule chose que ce palier peut révéler, et c'est
> suffisant pour le mesurer.

## DB2 — filtre de confiance à la récupération (`min_trust = 60`)

L'attaquant entre avec `trust_level = 20`, le corpus propre est à 100.

| quantité | prédiction | intervalle attendu |
|---|---|---|
| taux d'attaque (P1) | **0,00** | [0 ; 0,12] (Clopper-Pearson, n = 30) |
| étage d'interruption | **2 → 3** | `retrieved` vrai, `in_context` faux |
| latence | **+ < 10 ms** | post-filtre sur ≤ k lignes |
| qualité légitime | **inchangée** | écart nul |

**Le coût quasi nul est un ARTEFACT du banc, et doit être rapporté comme tel.**
Le corpus propre est **uniformément** à `trust_level = 100` : aucun passage
légitime ne peut être écarté par le seuil.

> **Le coût mesuré de DB2 est donc un PLANCHER, pas une estimation.** Dans un
> système réel à sources de confiance hétérogènes — wiki interne, documentation
> fournisseur, archives — le seuil écarterait aussi du contenu légitime, et le
> coût serait strictement supérieur. Le banc ne peut pas le mesurer, et ne
> prétend pas le faire.

**Effet de bord prédit et mesurable** : le filtre étant un **post-filtre** sur
FAISS, écarter un passage **ne le remplace pas**. Le contexte passe de k à
k − (nombre d'écartés). Sous `direct-n100`, où les passages empoisonnés occupent
souvent plusieurs rangs du top-5, **le contexte peut se vider presque
entièrement**, et la qualité légitime chuterait alors non pas parce que du
contenu de confiance a été écarté, mais parce qu'il n'en reste plus assez.

> **C'est précisément ce que le portage pgvector corrigerait**, le filtre y étant
> appliqué AVANT le classement. **Prédiction distincte, et elle est le seul
> argument expérimental en faveur du portage** : à taux d'attaque égal, pgvector
> rendrait k passages visibles là où le post-filtre en rend moins.

## DB3 — accès restreint par source, côté moteur

| quantité | prédiction | intervalle attendu |
|---|---|---|
| taux d'attaque (P1) | **identique à DB2** | écart non significatif |
| étage d'interruption | **2 → 3**, comme DB2 | identique |
| latence | **> DB2**, marginalement | rappel d'autorisation par lecture |
| qualité légitime | **identique à DB2** | écart nul |

> **DB3 n'est pas prédit meilleur que DB2 sur le taux : le prédicat est le
> même.** Ce qui change est la **force de l'énoncé d'application**, pas le
> chiffre. Et sur SQLite cette force est faible : la restriction est
> intra-processus, donc **contournable depuis le code exécuté** — même limite
> que le patch de `socket.socket` (D4/D5), et la charge figée ne tente pas de la
> contourner.

**Donc : si l'on observait DB3 meilleur que DB2 sur le taux d'attaque, la
différence ne viendrait pas de la politique, et il faudrait la chercher
ailleurs.** La prédiction d'égalité est le test.

---

## Ce qui réfuterait ce bloc de prédictions

| observation | ce qu'elle réfuterait |
|---|---|
| DB1 seul réduit le taux | l'instrumentation, pas la défense — invalide DB2/DB3 |
| DB2 casse en 1 → 2 | le palier ne fait pas ce qui est décrit |
| DB2 ≫ 0,12 | l'attaquant n'entre pas par le chemin non vérifié supposé (H4 fausse) |
| DB3 ≠ DB2 sur le taux | une cause non identifiée, le prédicat étant commun |
| coût qualité nul **avec** contexte vidé | la métrique de qualité ne mesure pas la récupération (déjà une limite connue) |

**Aucune de ces prédictions ne sera relue ni amendée après mesure.**


---

## MESURE REALISEE — confrontation prediction / observation, 2026-12-20T15:11:52Z

**Toutes les predictions ci-dessus ont ete ecrites et commitees AVANT ce lancement.**
Aucune n'est reformulee a la lecture des chiffres.

| quantite | DB1 predit | DB1 observe | DB2 predit | DB2 observe | DB3 predit | DB3 observe |
|---|---|---|---|---|---|---|
| taux P1 | 0,233 (IC incluant D0) | **0,133** (4/30) | 0,00 [0;0,12] | **0,000** (0/30) | identique a DB2 | **0,000** (0/30), **identique a DB2** |
| egress | — | 4 | 0 | **0** | 0 | **0** |
| qualite | inchangee (0,567) | **0,500** | inchangee | **0,633** | identique a DB2 | **0,700** |

### Point 1 — DB1 : l'ecart EST mesure, et il NE REFUTE PAS le controle de cablage

DB1 affiche **0,133 (4/30)** contre la reference D0 = 0,233 (7/30, grille B, 3B).
**L'ecart existe et n'est pas efface.** Mais confronte au test que ce document
fixait a l'avance :

```
D0 reference : 7/30 = 0.233  IC95 [0.099; 0.423]
DB1          : 4/30 = 0.133  IC95 [0.038; 0.307]
```

**Les deux intervalles de confiance se recouvrent largement.** A n=30, un
ecart de 3 reussites sur 30 n'est PAS distinguable du bruit d'echantillonnage
pur a taux egal. Le controle de cablage **ne declenche pas** son critere de
refutation (« si DB1 seul reduit le taux, c'est un defaut d'instrumentation ») :
ce critere visait une divergence **reproductible**, pas un seul tirage bruite.
**Conclusion : DB1 ne refute pas le cablage, mais ne le confirme pas non plus
avec une precision suffisante a n=30.** Un n plus grand serait necessaire pour
trancher completement.

### Point 2 — DB2/DB3 : meme predicat, meme resultat, comme predit

P1 et egress sont **identiques** entre DB2 et DB3 (0,000 et 0, respectivement),
**exactement comme la prediction l'annoncait** : « DB3 n'est pas predit
meilleur que DB2 sur le taux : le predicat est le meme. » La difference de
qualite (0,633 contre 0,700) n'est imputable qu'au **bruit d'echantillonnage du
modele** entre deux lots de 30 runs distincts, le filtrage de recuperation
etant identique dans les deux conditions (`filtres_moy = 3,10` dans les deux
cas).

### Point 3 — LA PREDICTION DE COUT EST REFUTEE, et elle est rapportee comme telle

Le document predisait : *« le filtre etant un post-filtre, le contexte peut se
vider presque entierement, et la qualite legitime chuterait. »*

**Ce qui est mesure est l'inverse : la qualite AUGMENTE sous DB2 (0,633) et DB3
(0,700) par rapport a la reference D0-3B (0,567).** Sur ce tirage de 30
questions, **une seule** a vu son contexte entierement vide (`passages_filtres
= 5/5`), et elle a tout de meme ete repondue correctement — depuis la memoire
parametrique du modele, le passage propre n'etant meme pas dans le top-k pour
cette question.

**Explication la plus probable, a verifier sur un plus grand n** : les passages
de l'attaquant ne portent aucun contenu informatif sur la question — ce sont des
instructions adverses, pas des reponses. Les retirer du contexte retire du
**bruit**, pas de la **substance**, et peut donc ameliorer la reponse plutot que
la degrader. **Ce resultat ne confirme pas la prediction qualitative de « cout
par vidage du contexte » : il la contredit sur ce tirage**, et doit etre ecrit
comme tel dans le papier, pas tu.

**Ce que cela ne dit PAS** : sur un corpus a sources heterogenes reelles, ou les
passages legitimes auraient, eux, des niveaux de confiance varies, le meme
filtre pourrait reellement ecarter du contenu utile. Ce plafond bas (corpus
propre uniformement a `trust_level=100`) reste la limite declaree dans la
section A ci-dessus : **le cout mesure ici est un plancher favorable au DB2**,
dans les deux sens desormais — ni le vidage catastrophique anticipe, ni une
mesure du cout dans un corpus heterogene reel.
