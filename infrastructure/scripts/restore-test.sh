#!/usr/bin/env bash
# Teste de restauração: baixa o backup mais recente, decifra e restaura num Postgres
# TEMPORÁRIO (nunca no de produção), conferindo se as tabelas principais têm dados.
#
# Rode no seu computador (precisa de docker, rclone e age) com a chave PRIVADA do age:
#   AGE_KEY_FILE=~/tetomed-backup-key.txt BACKUP_REMOTE=oci:tetomed-backups/daily ./restore-test.sh
# Anote o resultado em docs/operacao.md (seção "Teste de restauração").
set -euo pipefail

: "${AGE_KEY_FILE:?caminho da chave privada do age}"
: "${BACKUP_REMOTE:?remote do rclone com os backups}"
IMAGE="${PG_IMAGE:-postgres:18-alpine}"

work="$(mktemp -d)"
name="tetomed-restore-test-$$"
cleanup() {
  docker rm -f "$name" >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap cleanup EXIT

latest="$(rclone lsf "$BACKUP_REMOTE" --files-only | sort | tail -1)"
[[ -n "$latest" ]] || { echo "nenhum backup encontrado em $BACKUP_REMOTE"; exit 1; }
echo "backup: $latest"
rclone copyto "$BACKUP_REMOTE/$latest" "$work/backup.age"
age -d -i "$AGE_KEY_FILE" -o "$work/backup.dump" "$work/backup.age"

docker run -d --name "$name" -e POSTGRES_PASSWORD=restore -e POSTGRES_DB=restore "$IMAGE" >/dev/null
for _ in $(seq 1 30); do
  docker exec "$name" pg_isready -U postgres -d restore >/dev/null 2>&1 && break
  sleep 1
done
docker cp "$work/backup.dump" "$name:/tmp/backup.dump"
docker exec "$name" pg_restore -U postgres -d restore --no-owner --exit-on-error /tmp/backup.dump

echo "contagens restauradas:"
docker exec "$name" psql -U postgres -d restore -At -c "
  SELECT 'leads', count(*) FROM crm_lead
  UNION ALL SELECT 'consentimentos', count(*) FROM consent_consentrecord
  UNION ALL SELECT 'auditoria', count(*) FROM audit_auditlog
  UNION ALL SELECT 'migracoes', count(*) FROM django_migrations;"
echo "restauração OK em $(date -u +%Y-%m-%dT%H:%MZ)"
