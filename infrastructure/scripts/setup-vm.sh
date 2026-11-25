#!/usr/bin/env bash
# Preparação da VM Oracle (Ubuntu 24.04, ARM Ampere A1). Rode UMA vez como root:
#   curl -fsSL https://raw.githubusercontent.com/OWNER/REPO/main/infrastructure/scripts/setup-vm.sh | sudo bash
# ou, com o repositório já clonado em /opt/tetomed/repo:
#   sudo bash /opt/tetomed/repo/infrastructure/scripts/setup-vm.sh
#
# Faz: atualizações automáticas de segurança, Docker com rotação de logs, swap,
# age + rclone, firewall (80/443 só Cloudflare) e os timers de backup e alertas.
set -euo pipefail

REPO_URL="${REPO_URL:-}"
APP_DIR=/opt/tetomed/repo
[[ "$(id -u)" == "0" ]] || { echo "rode como root (sudo)"; exit 1; }

echo "== pacotes e atualizações automáticas de segurança"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q ca-certificates curl git unattended-upgrades age rclone iptables
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
EOF
cat > /etc/apt/apt.conf.d/52tetomed-unattended <<'EOF'
// Reinicia sozinha às 4h (horário da VM) quando uma atualização de kernel exigir.
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "04:00";
Unattended-Upgrade::Remove-Unused-Dependencies "true";
EOF

echo "== Docker (repositório oficial) com rotação de logs"
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi
mkdir -p /etc/docker
cat > /etc/docker/daemon.json <<'EOF'
{
  "log-driver": "json-file",
  "log-opts": { "max-size": "10m", "max-file": "5" },
  "live-restore": true
}
EOF
systemctl enable --now docker
systemctl restart docker

echo "== journald limitado a 500 MB"
mkdir -p /etc/systemd/journald.conf.d
printf '[Journal]\nSystemMaxUse=500M\n' > /etc/systemd/journald.conf.d/tetomed.conf
systemctl restart systemd-journald

echo "== swap de 2 GB (folga para builds e picos)"
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q /swapfile /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "== repositório"
if [[ ! -d "$APP_DIR/.git" ]]; then
  [[ -n "$REPO_URL" ]] || { echo "defina REPO_URL=https://github.com/... (ou clone em $APP_DIR)"; exit 1; }
  mkdir -p /opt/tetomed && git clone "$REPO_URL" "$APP_DIR"
fi

echo "== configuração dos scripts"
mkdir -p /etc/tetomed
if [[ ! -f /etc/tetomed/ops.env ]]; then
  cp "$APP_DIR/infrastructure/production/ops.env.example" /etc/tetomed/ops.env
  chmod 600 /etc/tetomed/ops.env
  echo "   -> preencha /etc/tetomed/ops.env"
fi
chmod +x "$APP_DIR"/infrastructure/scripts/*.sh

echo "== timers (backup diário, alerta de disco, firewall semanal)"
cp "$APP_DIR"/infrastructure/systemd/*.service "$APP_DIR"/infrastructure/systemd/*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now tetomed-backup.timer tetomed-health.timer tetomed-firewall.timer

echo "== firewall: 80/443 só Cloudflare"
"$APP_DIR/infrastructure/scripts/cloudflare-firewall.sh" || echo "   (rode de novo depois que o Docker estiver no ar)"

cat <<EOF

Pronto. Próximos passos (docs/operacao.md, seção "Primeiro deploy"):
  1. Preencha $APP_DIR/infrastructure/production/.env.prod e /etc/tetomed/ops.env
  2. rclone config  (remotes "oci" e "offsite")
  3. $APP_DIR/infrastructure/scripts/deploy.sh
EOF
