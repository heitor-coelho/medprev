#!/usr/bin/env bash
# Funções comuns dos scripts de operação. Lê /etc/tetomed/ops.env.
set -euo pipefail

OPS_ENV="${OPS_ENV:-/etc/tetomed/ops.env}"
if [[ -f "$OPS_ENV" ]]; then
  # shellcheck disable=SC1090
  source "$OPS_ENV"
fi

compose() {
  docker compose -f "${COMPOSE_FILE:?}" --env-file "${ENV_FILE:?}" "$@"
}

# Valor de uma variável do .env.prod sem carregar o arquivo inteiro no ambiente.
env_value() {
  grep -E "^$1=" "${ENV_FILE:?}" | tail -1 | cut -d= -f2-
}

# Push no celular (ntfy). Nunca coloque dado pessoal na mensagem.
alert() {
  local title="$1" message="$2"
  echo "[alerta] $title: $message" >&2
  if [[ -n "${ALERT_NTFY_URL:-}" ]]; then
    curl -fsS -m 10 -H "Title: TetoMed: $title" -H "Priority: high" -H "Tags: warning" \
      -d "$message" "$ALERT_NTFY_URL" >/dev/null || true
  fi
}

heartbeat() {
  local suffix="${1:-}"
  if [[ -n "${BACKUP_HEARTBEAT_URL:-}" ]]; then
    curl -fsS -m 10 --retry 3 "${BACKUP_HEARTBEAT_URL}${suffix}" >/dev/null || true
  fi
}
