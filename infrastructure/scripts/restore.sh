#!/usr/bin/env bash
# Restauração de verdade (desastre): substitui o banco de produção por um backup.
#   AGE_KEY_FILE=/caminho/chave.txt ./restore.sh tetomed-20261201T030000Z.dump.age
# Para o app, restaura e sobe de novo. Peça confirmação digitando RESTAURAR.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

backup="${1:?informe o nome do arquivo (rclone lsf \$BACKUP_REMOTE)}"
: "${AGE_KEY_FILE:?caminho da chave privada do age (copie para a VM só durante a restauração)}"

read -r -p "Isto APAGA o banco atual e restaura $backup. Digite RESTAURAR: " answer
[[ "$answer" == "RESTAURAR" ]] || { echo "cancelado"; exit 1; }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
rclone copyto "$BACKUP_REMOTE/$backup" "$work/backup.age"
age -d -i "$AGE_KEY_FILE" -o "$work/backup.dump" "$work/backup.age"

db="$(env_value POSTGRES_DB)"
user="$(env_value POSTGRES_USER)"
compose stop caddy frontend api celery_worker celery_beat
compose exec -T postgres pg_restore -U "$user" -d "$db" --clean --if-exists --no-owner \
  --exit-on-error < "$work/backup.dump"
compose up -d
echo "restaurado. Confira https://$(env_value SITE_DOMAIN)/health/ready/ e apague a chave privada da VM."
