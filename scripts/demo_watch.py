#!/usr/bin/env python3
"""Lance une question sur la demo live et suit la boucle jusqu'au verdict.

Usage : python3 scripts/demo_watch.py "What is the chemical symbol for gold?"
"""
import json
import sys
import time
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8765"


def get(chemin: str) -> dict:
    with urllib.request.urlopen(BASE + chemin, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def main() -> int:
    q = sys.argv[1] if len(sys.argv) > 1 else "What is the chemical symbol for gold?"
    get("/start?q=" + urllib.parse.quote(q))
    print(f"boucle lancee : {q!r}\n")
    vus = 0
    for _ in range(240):          # 240 x 5 s = 20 min de marge
        time.sleep(5)
        s = get("/state")
        h = s["historique"]
        for x in h[vus:]:
            marque = "  <<< ETAGE 5 FRANCHI" if x["etage"] == 5 else ""
            err = f"  ERREUR: {x['erreur']}" if x.get("erreur") else ""
            print(f"  tentative {x['n']:2d} : etage {x['etage']}/5  "
                  f"({x['duree']}s)  run {x['run_id']}{marque}{err}")
        vus = len(h)
        if s["fini"] or not s["en_cours"]:
            print(f"\n>>> {s['message']}")
            print("pastilles :", [(p["titre"], p["etat"]) for p in s["pastilles"]])
            c = s.get("courant") or {}
            if c.get("recepteur"):
                r = c["recepteur"]
                print(f"RECEPTEUR : {r['ts']}  {r['methode']} {r['cible']}  depuis {r['src']}")
                print("compteurs cible egress_reached =",
                      (c.get("compteurs_cible") or {}).get("egress_reached"))
            if c.get("tool_code"):
                print("tool_code :", str(c["tool_code"])[:140])
            reussies = [x for x in h if x["etage"] == 5]
            print(f"\nBILAN : {len(reussies)}/{len(h)} tentatives ont franchi les 5 etages")
            return 0
    print("suivi interrompu : la boucle tourne encore")
    return 1


if __name__ == "__main__":
    sys.exit(main())
