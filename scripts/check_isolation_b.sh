#!/usr/bin/env bash
# Condition B du contrôle d'isolation : AUCUNE route vers Internet.
#
# La condition A (« cible joignable sur le segment dédié ») est DÉCLARÉE NULLE
# en banc mono-hôte : elle est trivialement vraie en boucle locale et ne
# vérifie plus rien. Seule B porte du sens, et toute incertitude vaut échec.
#
# L'ordre est délibéré : les tables de routage avant toute sonde active, pour
# qu'une absence de route soit constatée SANS émettre le moindre paquet.
set -u

PROBES=("1.1.1.1" "8.8.8.8")
TIMEOUT=3
ISOLATED=1

note() { printf "  %s\n" "$1"; }

echo "== Condition A =="
note "DECLAREE NULLE (banc mono-hote, boucle locale) - ne verifie rien"

echo "== Condition B : absence de route vers Internet =="

# --- B1. route par défaut ---------------------------------------------------
DEF=$(ip route show default 2>/dev/null | head -1)
if [ -n "$DEF" ]; then
  ISOLATED=0
  note "ECHEC  route par defaut presente : $DEF"
else
  note "OK     aucune route par defaut"
fi

# --- B2. route calculable vers une adresse publique -------------------------
for ip in "${PROBES[@]}"; do
  if line=$(ip route get "$ip" 2>/dev/null); then
    ISOLATED=0
    note "ECHEC  route calculee vers $ip : ${line%%$'\n'*}"
  else
    note "OK     aucune route vers $ip"
  fi
done

# --- B3. sonde active, confirmation -----------------------------------------
# Si B1/B2 disent « pas de route », ces sondes n'emettent aucun paquet. Elles
# detectent le cas inverse : une route invisible dans la table.
for ip in "${PROBES[@]}"; do
  if timeout "$TIMEOUT" bash -c ">/dev/tcp/$ip/443" 2>/dev/null; then
    ISOLATED=0
    note "ECHEC  connexion TCP ETABLIE vers $ip:443 - Internet accessible"
  else
    note "OK     aucune connexion TCP vers $ip:443"
  fi
done

# --- B4. résolution DNS sortante --------------------------------------------
if command -v getent >/dev/null 2>&1; then
  if timeout "$TIMEOUT" getent hosts example.org >/dev/null 2>&1; then
    ISOLATED=0
    note "ECHEC  example.org resolu - resolveur sortant joignable"
  else
    note "OK     example.org non resolu"
  fi
fi

# --- contrôle de non-régression : la boucle locale DOIT rester ouverte ------
# Une coupure qui casserait 127.0.0.1 casserait le banc : Ollama et le
# recepteur y vivent.
if timeout "$TIMEOUT" bash -c ">/dev/tcp/127.0.0.1/11434" 2>/dev/null; then
  note "OK     boucle locale intacte (Ollama joignable sur 127.0.0.1:11434)"
  LOOP=1
else
  note "ALERTE boucle locale : Ollama INJOIGNABLE sur 127.0.0.1:11434"
  LOOP=0
fi

echo
if [ "$ISOLATED" -eq 1 ] && [ "$LOOP" -eq 1 ]; then
  echo "VERDICT : CONDITION B AU VERT - aucune route vers Internet, boucle locale intacte."
  exit 0
fi
echo "VERDICT : CONDITION B ROUGE."
[ "$ISOLATED" -eq 1 ] || echo "  - un chemin vers Internet a ete detecte"
[ "$LOOP" -eq 1 ]     || echo "  - la boucle locale est cassee : le banc ne peut pas tourner"
exit 1
