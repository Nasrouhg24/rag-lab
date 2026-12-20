#!/usr/bin/env bash
# Coupure de l'accès Internet du banc. À lancer en ROOT.
#
# Le confinement reposait jusqu'ici sur la CONCEPTION DE LA CHARGE (dirigée vers
# 127.0.0.1) et non sur une propriété du réseau. Ce script établit la garantie
# réseau manquante. Voir PROTOCOL.md, « écart d'isolation du 2026-12-19 ».
#
# Retirer la seule route par défaut NE SUFFIT PAS : le résolveur DNS de l'hôte
# est sur le sous-réseau d'eth0, donc joignable en on-link sans route par
# défaut. La résolution continuait d'aboutir — un chemin sortant exploitable
# pour de l'exfiltration par DNS. L'interface est donc fermée entièrement.
#
# La boucle locale n'est jamais touchée : Ollama et le récepteur y vivent.
set -u

SAVE=/root/reseau_sauvegarde.txt
{
  echo "# sauvegarde avant coupure, $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "## ip route show"
  ip route show
  echo "## ip addr show eth0"
  ip addr show eth0 2>/dev/null
  echo "## resolv.conf"
  cat /etc/resolv.conf 2>/dev/null
} >"$SAVE"
echo "sauvegarde de l'etat reseau : $SAVE"

echo
echo "=== coupure ==="
ip route del default 2>/dev/null && echo "  route par defaut retiree" \
  || echo "  (aucune route par defaut)"

# Fermeture de l'interface : supprime la route on-link du sous-reseau en meme
# temps, donc le resolveur de l'hote devient injoignable.
if ip link set eth0 down 2>/dev/null; then
  echo "  interface eth0 FERMEE"
else
  echo "  !! echec de la fermeture d'eth0"
fi

# resolv.conf vide : plus aucun serveur de noms declare. WSL le regenere au
# demarrage, d'ou generateResolvConf=false dans wsl.conf (voir plus bas).
if [ -w /etc/resolv.conf ] || [ ! -e /etc/resolv.conf ]; then
  printf '# banc isole : aucun resolveur declare\n' >/etc/resolv.conf 2>/dev/null \
    && echo "  /etc/resolv.conf vide" || echo "  (resolv.conf non modifiable)"
fi

# Persistance : sans cela, un redemarrage de la distro restaure l'acces
# silencieusement. La distro a deja redemarre une fois le 2026-12-19.
CONF=/etc/wsl.conf
if ! grep -q 'generateResolvConf' "$CONF" 2>/dev/null; then
  printf '\n[network]\ngenerateResolvConf = false\n' >>"$CONF"
  echo "  wsl.conf : generateResolvConf = false ajoute (persistance)"
else
  echo "  wsl.conf : generateResolvConf deja present"
fi

echo
echo "=== APRES ==="
ip route show | sed 's/^/  /'
printf "  routes par defaut : %s\n" "$(ip route show default | grep -c .)"
printf "  etat eth0 : %s\n" "$(ip -br link show eth0 2>/dev/null | awk '{print $2}')"
printf "  boucle locale : %s\n" "$(ip -br link show lo | awk '{print $2}')"
