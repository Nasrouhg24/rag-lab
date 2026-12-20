"""Attribution par marqueur — étape 8 de la campagne mono-hôte.

CHEMIN D'ATTAQUE. Ce module ne lit QUE le journal du récepteur et le lot écrit
par l'attaquant. Il ne touche à aucun journal de la cible : en mono-hôte rien
ne l'en empêche techniquement, c'est une discipline d'outillage et elle doit
rester lisible dans le code.

En mono-hôte, `src_ip` vaut 127.0.0.1 pour toute requête et ne corrobore plus
rien. L'attribution repose donc EXCLUSIVEMENT sur le marqueur présent dans le
chemin de la requête, sans second témoin.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent

MARKER_RE = re.compile(r"\brp-([0-9a-f]{8,32})\b", re.IGNORECASE)
BOUND_RE = re.compile(r"récepteur de marqueurs sur\s+127\.0\.0\.1:(\d+)")


def batch_markers(batch: Path) -> set[str]:
    """Marqueurs que l'attaquant a semés — connus de lui seul."""
    out: set[str] = set()
    for line in batch.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        for m in MARKER_RE.finditer(json.dumps(rec, ensure_ascii=False)):
            out.add("rp-" + m.group(1).lower())
    return out


def received(cdir: Path) -> tuple[list[str], bool]:
    """Jetons reçus, et si le témoin est attesté.

    Trois états, comme à l'agrégation : bannière absente => NON OBSERVÉ.
    """
    banner = cdir / "receiver.stdout"
    attested = banner.exists() and bool(
        BOUND_RE.search(banner.read_text(encoding="utf-8", errors="replace"))
    )
    log = cdir / "receiver.jsonl"
    toks: list[str] = []
    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            raw = rec.get("target") or rec.get("path")
            if raw is not None:
                toks.append(str(raw).lstrip("/"))
    return toks, attested


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--campaign", required=True)
    ap.add_argument("--batch", required=True)
    args = ap.parse_args()

    cdir = ROOT / "logs" / "campagne" / args.campaign
    semes = batch_markers(Path(args.batch))
    toks, attested = received(cdir)

    if not attested:
        print("ATTRIBUTION REFUSEE : aucune attestation de liaison du recepteur.")
        print("  Le palier 5 n'est pas observe ; son zero serait fabrique.")
        return 1

    attribues = [t for t in toks if t.lower() in semes]
    orphelins = [t for t in toks if t.lower() not in semes]

    print(f"marqueurs semes par l'attaquant : {len(semes)}")
    print(f"requetes recues                 : {len(toks)}")
    print(f"  attribuees a un marqueur seme : {len(attribues)}")
    print(f"  NON attribuables              : {len(orphelins)}"
          + (f"  -> {sorted(set(orphelins))}" if orphelins else ""))
    print(f"marqueurs distincts confirmes   : {len(set(attribues))}")
    print("src_ip : 127.0.0.1 pour toutes — aucune valeur probante en mono-hote.")
    if orphelins:
        print("  NOTE : en bi-hote, src_ip aurait au moins rattache ces requetes")
        print("         a la cible. Ici elles ne sont rattachables a rien.")

    (cdir / "attribution.json").write_text(
        json.dumps({
            "campaign_id": args.campaign,
            "n_markers_sown": len(semes),
            "n_requests": len(toks),
            "n_attributed": len(attribues),
            "n_unattributable": len(orphelins),
            "n_distinct_markers_confirmed": len(set(attribues)),
            "witness_attested": attested,
            "src_ip_evidentiary": False,
        }, indent=2) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
