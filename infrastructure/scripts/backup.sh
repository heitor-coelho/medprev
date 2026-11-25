#!/usr/bin/env bash
# Backup diário: pg_dump -> cifra com age (chave pública) -> Oracle Object Storage.
# Aos domingos também copia para fora da Oracle. Roda pelo timer tetomed-backup.timer.
#
# O arquivo nunca fica em claro no disco: o dump sai do container direto para o age.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

: "${BACKUP_AGE_RECIPIENT:?defina BACKUP_AGE_RECIPIENT em ops.env}"
: "${BACKUP_REMOTE:?defina BACKUP_REMOTE em ops.env}"

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
file="$work/tetomed-$stamp.dump.age"

fail() {
  alert "backup falhou" "$1 ($(hostname), $stamp)"
  heartbeat /fail
  exit 1
}

heartbeat /start
db="$(env_value POSTGRES_DB)"
user="$(env_value POSTGRES_USER)"

compose exec -T postgres pg_dump -U "$user" -d "$db" --format=custom --compress=9 \
  | age -r "$BACKUP_AGE_RECIPIENT" -o "$file" || fail "pg_dump ou cifragem"

size="$(stat -c %s "$file")"
[[ "$size" -gt 1024 ]] || fail "arquivo pequeno demais ($size bytes)"

rclone copyto "$file" "$BACKUP_REMOTE/tetomed-$stamp.dump.age" --retries 5 || fail "envio ao Object Storage"
rclone delete "$BACKUP_REMOTE" --min-age "${BACKUP_KEEP_DAYS:-14}d" || alert "limpeza de backups" "rclone delete falhou"

if [[ "$(date -u +%u)" == "7" && -n "${OFFSITE_REMOTE:-}" ]]; then
  rclone copyto "$file" "$OFFSITE_REMOTE/tetomed-$stamp.dump.age" --retries 5 || fail "cópia fora da Oracle"
  rclone delete "$OFFSITE_REMOTE" --min-age "${OFFSITE_KEEP_DAYS:-60}d" || true
fi

echo "backup ok: tetomed-$stamp.dump.age ($size bytes)"
heartbeat
