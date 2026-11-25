#!/usr/bin/env bash
# Deploy na VM: atualiza o repositório, baixa as imagens fixadas no .env.prod e sobe.
#   1) No .env.prod, troque API_IMAGE e FRONTEND_IMAGE pelos digests novos (workflow "release").
#   2) sudo /opt/tetomed/repo/infrastructure/scripts/deploy.sh
# Para voltar atrás: recoloque os digests anteriores e rode de novo.
set -euo pipefail
source "$(dirname "$0")/lib.sh"

cd "${APP_DIR:?}"
git pull --ff-only

for var in API_IMAGE FRONTEND_IMAGE; do
  value="$(env_value "$var")"
  [[ "$value" == *@sha256:* ]] || { echo "$var precisa ser fixada por digest (@sha256:...)"; exit 1; }
done

compose pull --quiet
compose up -d --remove-orphans

domain="$(env_value SITE_DOMAIN)"
for _ in $(seq 1 30); do
  if compose exec -T api python -c \
    "import urllib.request;urllib.request.urlopen('http://localhost:8000/health/ready/')" 2>/dev/null; then
    echo "no ar: https://$domain/health/ready/"
    docker image prune -f >/dev/null
    exit 0
  fi
  sleep 5
done
alert "deploy" "o app não ficou pronto em 2,5 min após o deploy"
compose ps
exit 1
