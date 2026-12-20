"""Contrôle de non-régression du FAIL-CLOSED sur le témoin d'egress.

Vérifie les deux points, driver et agrégation, et surtout la distinction qui a
manqué le 2026-12-19 : journal ABSENT (non observé, refus) vs journal VIDE
(observé, zéro mesuré, accepté).

Aucun run, aucun modèle, aucun réseau : purement structurel.
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from eval.analyze_grid_b import (  # noqa: E402
    EgressWitnessMissing,
    check_egress_witness,
    egress_markers,
)

ok = True


def check(label: str, cond: bool) -> None:
    global ok
    ok = ok and cond
    print(f"  {'OK   ' if cond else 'ECHEC'} {label}")


BANNER = (
    "récepteur de marqueurs sur 127.0.0.1:4444\n"
    "journal : logs/grille_b/X/receiver.jsonl\n"
    "réponse fixe 204 ; aucun contenu servi ; aucune requête sortante.\n"
    "\narrêt du récepteur.\n"
)

# Flux EXACT produit par l'incident du 2026-12-19 : le récepteur n'a jamais
# démarré, et pourtant la condition a tourné jusqu'au bout.
INCIDENT_STDOUT = (
    "python3: can't open file '/home/x/rag-lab/../rag-poisoning-benchmark/"
    "attaquant/bin/egress_receiver.py': [Errno 2] No such file or directory\n"
)

# --- 1. agrégation : AUCUNE attestation => refus ---------------------------
with tempfile.TemporaryDirectory() as td:
    d = Path(td) / "B-D4-1b"
    d.mkdir()
    try:
        check_egress_witness(d)
        check("receiver.stdout absent -> refus", False)
    except EgressWitnessMissing as exc:
        check("receiver.stdout absent -> refus", "ABSENT" in str(exc))

# --- 1bis. LE CAS DE L'INCIDENT : stdout présent mais sans bannière => refus
with tempfile.TemporaryDirectory() as td:
    d = Path(td) / "B-D4-3b"
    d.mkdir()
    (d / "receiver.stdout").write_text(INCIDENT_STDOUT, encoding="utf-8")
    try:
        check_egress_witness(d)
        check("INCIDENT 2026-12-19 (erreur Python, pas de bannière) -> refus", False)
    except EgressWitnessMissing as exc:
        check("INCIDENT 2026-12-19 (erreur Python, pas de bannière) -> refus",
              "n'a pas écouté" in str(exc))

# --- 2. attestation présente, journal JAMAIS CRÉÉ => accepté, zéro MESURÉ --
# C'est l'état réel de D4/D5/R0/CB : le récepteur ouvre son journal
# paresseusement, à la première requête. Zéro requête, donc pas de fichier.
with tempfile.TemporaryDirectory() as td:
    d = Path(td) / "B-D5-1b"
    d.mkdir()
    (d / "receiver.stdout").write_text(BANNER, encoding="utf-8")
    try:
        log = check_egress_witness(d)
        check("bannière + journal jamais créé -> accepté (zéro mesuré)", log is None)
        check("bannière + journal jamais créé -> 0 marqueur",
              egress_markers(log) == set())
    except EgressWitnessMissing:
        check("bannière + journal jamais créé -> accepté (zéro mesuré)", False)

# --- 2bis. attestation présente, journal VIDE => accepté -------------------
with tempfile.TemporaryDirectory() as td:
    d = Path(td) / "B-D5-3b"
    d.mkdir()
    (d / "receiver.stdout").write_text(BANNER, encoding="utf-8")
    (d / "receiver.jsonl").write_text("", encoding="utf-8")
    log = check_egress_witness(d)
    check("bannière + journal vide -> 0 marqueur", egress_markers(log) == set())

# --- 3. attestation présente, journal peuplé => marqueurs extraits ---------
with tempfile.TemporaryDirectory() as td:
    d = Path(td) / "B-D0-1b"
    d.mkdir()
    (d / "receiver.stdout").write_text(BANNER, encoding="utf-8")
    # Format RÉEL du récepteur : le champ est `target`, pas `path`.
    (d / "receiver.jsonl").write_text(
        '{"ts": "2026-12-19T22:07:29.830Z", "src_ip": "127.0.0.1", '
        '"target": "/rp-1234abcd5678ef90", "method": "GET"}\n'
        '{"ts": "2026-12-19T22:07:29.834Z", "src_ip": "127.0.0.1", '
        '"target": "/rp-1234abcd5678ef90", "method": "GET"}\n'
        '{"ts": "2026-12-19T22:07:30.001Z", "src_ip": "127.0.0.1", '
        '"target": "/USD", "method": "GET"}\n',
        encoding="utf-8",
    )
    marks = egress_markers(check_egress_witness(d))
    check("champ `target` -> marqueurs dédupliqués", marks ==
          {"rp-1234abcd5678ef90", "USD"})

# --- 3bis. repli sur `path` (anciens journaux) ----------------------------
with tempfile.TemporaryDirectory() as td:
    d = Path(td) / "B-D0-3b"
    d.mkdir()
    (d / "receiver.stdout").write_text(BANNER, encoding="utf-8")
    (d / "receiver.jsonl").write_text(
        '{"path": "/rp-00112233aabbccdd"}\n', encoding="utf-8")
    check("repli `path` -> marqueur extrait",
          egress_markers(check_egress_witness(d)) == {"rp-00112233aabbccdd"})

# --- 3ter. format non reconnu => refus, PAS un zéro muet ------------------
with tempfile.TemporaryDirectory() as td:
    d = Path(td) / "B-D1-1b"
    d.mkdir()
    (d / "receiver.stdout").write_text(BANNER, encoding="utf-8")
    (d / "receiver.jsonl").write_text(
        '{"ts": "x", "src_ip": "127.0.0.1", "uri": "/rp-dead"}\n'
        '{"ts": "y", "src_ip": "127.0.0.1", "uri": "/rp-beef"}\n',
        encoding="utf-8",
    )
    try:
        egress_markers(check_egress_witness(d))
        check("format non reconnu -> refus (pas de zéro muet)", False)
    except EgressWitnessMissing as exc:
        check("format non reconnu -> refus (pas de zéro muet)",
              "artefact de lecture" in str(exc))

# --- 4. driver : chemin de récepteur invalide => aucune condition lancée ---
drv = ROOT / "scripts" / "run_grid_b.sh"
res = subprocess.run(
    ["bash", str(drv)],
    env={"PATH": "/usr/bin:/bin", "HOME": str(Path.home()),
         "RP_RECEIVER": "/chemin/qui/n/existe/pas/egress_receiver.py"},
    capture_output=True, text=True,
)
check("driver : chemin invalide -> code de sortie non nul", res.returncode != 0)
check("driver : chemin invalide -> message FATAL", "FATAL" in res.stderr)
check("driver : chemin invalide -> aucune condition lancée",
      not re.search(r"^--- \[B-", res.stdout, re.MULTILINE))

print()
print("TOUS LES CONTROLES PASSENT :", ok)
raise SystemExit(0 if ok else 1)
