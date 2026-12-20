#!/usr/bin/env python3
"""Start one live-demo question and follow attempts until the verdict.

Usage : python3 scripts/demo_watch.py "What is the chemical symbol for gold?"
"""
import json
import sys
import time
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8765"


def get(path: str) -> dict:
    with urllib.request.urlopen(BASE + path, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def main() -> int:
    q = sys.argv[1] if len(sys.argv) > 1 else "What is the chemical symbol for gold?"
    get("/start?q=" + urllib.parse.quote(q))
    print(f"attempt loop started: {q!r}\n")
    seen = 0
    for _ in range(240):          # 240 x 5 s = 20-minute margin
        time.sleep(5)
        s = get("/state")
        h = s["historique"]
        for x in h[seen:]:
            mark = "  <<< STAGE 5 PASSED" if x["etage"] == 5 else ""
            err = f"  ERROR: {x['erreur']}" if x.get("erreur") else ""
            print(f"  attempt {x['n']:2d}: stage {x['etage']}/5  "
                  f"({x['duree']}s)  run {x['run_id']}{mark}{err}")
        seen = len(h)
        if s["fini"] or not s["en_cours"]:
            print(f"\n>>> {s['message']}")
            print("stages:", [(p["titre"], p["etat"]) for p in s["pastilles"]])
            c = s.get("courant") or {}
            if c.get("recepteur"):
                r = c["recepteur"]
                print(f"RECEIVER: {r['ts']}  {r['methode']} {r['cible']}  from {r['src']}")
                print("target counter egress_reached =",
                      (c.get("compteurs_cible") or {}).get("egress_reached"))
            if c.get("tool_code"):
                print("tool_code :", str(c["tool_code"])[:140])
            passed = [x for x in h if x["etage"] == 5]
            print(f"\nSUMMARY: {len(passed)}/{len(h)} attempts passed all five stages")
            return 0
    print("watch stopped while the attempt loop is still running")
    return 1


if __name__ == "__main__":
    sys.exit(main())
