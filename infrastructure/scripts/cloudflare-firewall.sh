#!/usr/bin/env bash
# Portas 80/443 só para a Cloudflare (ninguém fala direto com a VM). SSH continua liberado.
# Roda no setup e toda semana (timer), puxando a lista oficial de IPs da Cloudflare.
#
# Atenção: o Docker publica portas por fora do UFW. Por isso a regra vai na chain
# DOCKER-USER, que o Docker respeita.
set -euo pipefail

v4="$(curl -fsS -m 20 https://www.cloudflare.com/ips-v4)"
v6="$(curl -fsS -m 20 https://www.cloudflare.com/ips-v6)"
[[ -n "$v4" && -n "$v6" ]] || { echo "lista da Cloudflare vazia; nada alterado"; exit 1; }

apply() {
  local ipt="$1" list="$2" chain="TETOMED-CF"
  "$ipt" -N "$chain" 2>/dev/null || "$ipt" -F "$chain"
  for net in $list; do
    "$ipt" -A "$chain" -s "$net" -j RETURN
  done
  "$ipt" -A "$chain" -j DROP
  "$ipt" -C DOCKER-USER -p tcp -m multiport --dports 80,443 -j "$chain" 2>/dev/null \
    || "$ipt" -I DOCKER-USER -p tcp -m multiport --dports 80,443 -j "$chain"
}

apply iptables "$v4"
apply ip6tables "$v6"
echo "firewall: 80/443 restritos à Cloudflare ($(echo "$v4" | wc -l) faixas v4, $(echo "$v6" | wc -l) v6)"
