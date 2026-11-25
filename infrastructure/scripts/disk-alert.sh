#!/usr/bin/env bash
# Alerta de disco cheio (timer de hora em hora) e containers parados.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

limit="${DISK_ALERT_PERCENT:-85}"
for mount in / /var/lib/docker; do
  [[ -d "$mount" ]] || continue
  used="$(df --output=pcent "$mount" | tail -1 | tr -dc '0-9')"
  if [[ "$used" -ge "$limit" ]]; then
    alert "disco ${used}%" "$mount passou de ${limit}% em $(hostname). Veja docs/operacao.md > Disco cheio."
  fi
done

# Container que caiu e não voltou (o restart: unless-stopped resolve quase sempre).
down="$(compose ps --status exited --status restarting --format '{{.Service}}' 2>/dev/null \
  | grep -v '^migrate$' || true)"
if [[ -n "$down" ]]; then
  alert "serviço parado" "$(echo "$down" | tr '\n' ' ')em $(hostname)"
fi
