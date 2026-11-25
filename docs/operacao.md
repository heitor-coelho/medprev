# Operação (runbook)

O sistema roda sozinho numa VM Oracle Always Free, com a Cloudflare na frente. Este documento é
o que fazer **quando um alerta tocar** e nas poucas tarefas manuais. Arquivos citados ficam em
`infrastructure/`.

## Como está montado

```
médico ─► Cloudflare (DNS, TLS, WAF, Turnstile) ─► VM Oracle :443 (só IPs da Cloudflare)
                                                  └─ Caddy ─┬─ /api, /health ─► Django (gunicorn)
                                                            └─ resto ─────────► Next.js
Django ─► PostgreSQL · Redis · RabbitMQ ─► Celery (worker + beat: outbox, e-mails, resumo semanal)
```

- Compose de produção: `infrastructure/production/docker-compose.prod.yml` (tudo com
  `restart: unless-stopped`, imagens fixadas por digest, logs com rotação de 10 MB x 5).
- Segredos: `infrastructure/production/.env.prod` e `/etc/tetomed/ops.env`, **só na VM**.
- Timers (systemd): `tetomed-backup` (03:30 UTC), `tetomed-health` (de hora em hora: disco e
  serviços parados), `tetomed-firewall` (boot e semanal).
- Alertas chegam no celular pelo app **ntfy** (tópico em `ALERT_NTFY_URL`). Nenhuma mensagem
  leva dado pessoal.

## Onde olhar

| O quê | Onde |
|---|---|
| Site no ar | monitor externo (UptimeRobot ou Better Stack) em `https://SEU_DOMINIO/health/ready/` |
| Backup rodou | healthchecks.io (`BACKUP_HEARTBEAT_URL`): avisa se o ping diário **não** chegar |
| Erros do código | Sentry (sem dados pessoais: sem corpo, cookies, usuário ou variáveis) |
| Logs | `cd /opt/tetomed/repo/infrastructure/production && docker compose --env-file .env.prod logs -f --tail 100 api` |

Atalho usado abaixo (rode na VM):

```bash
cd /opt/tetomed/repo/infrastructure/production
alias dc='docker compose -f docker-compose.prod.yml --env-file .env.prod'
```

## Quando o alerta tocar

### "Site fora do ar" (monitor externo)

1. `dc ps`: algum serviço `Exited`/`Restarting`/`unhealthy`?
2. `curl -s localhost:80 -o /dev/null -w '%{http_code}'` dentro da VM e
   `dc exec api python -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8000/health/ready/').read())"`.
   A resposta diz qual componente falhou (`database`, `cache`, `broker`).
3. `dc logs --tail 200 <serviço>` do que falhou. Quase sempre resolve: `dc up -d`.
4. Se a VM não responde nem por SSH: reinicie pela console da Oracle (Compute > Instances >
   Reboot). Tudo sobe sozinho no boot.
5. Se o problema começou depois de um deploy: volte os digests anteriores (seção Deploy).

### "Disco X%"

```bash
df -h /; docker system df
docker image prune -af        # imagens antigas (as em uso ficam)
docker builder prune -af
sudo journalctl --vacuum-size=200M
```

Se for o banco crescendo, aumente o volume de boot na Oracle (até 200 GB grátis no total).

### "Backup falhou" ou healthchecks.io avisou que não houve backup

```bash
sudo systemctl status tetomed-backup.service
sudo journalctl -u tetomed-backup.service -n 50
sudo /opt/tetomed/repo/infrastructure/scripts/backup.sh   # roda na mão
```

Causas comuns: credencial do rclone expirada (`rclone lsd oci:`), bucket cheio, Postgres fora
do ar.

### "Serviço parado"

`dc up -d` e veja `dc logs --tail 200 <serviço>`. O `migrate` aparece como `Exited (0)`: normal.

### Erro novo no Sentry

Abra o evento, veja a rota e a mensagem. Corrija no código, rode os testes, publique (Deploy).

## Deploy

1. No GitHub: Actions > **release** > Run workflow (ou crie uma tag `v*`).
2. No resumo do job, copie `API_IMAGE`, `FRONTEND_IMAGE` e `APP_RELEASE` para o `.env.prod`.
   **Guarde os valores antigos** (para voltar atrás).
3. `sudo /opt/tetomed/repo/infrastructure/scripts/deploy.sh`
   (atualiza o repositório, baixa as imagens, aplica migrações e espera o `/health/ready/`).

Voltar atrás: recoloque os digests antigos e rode o `deploy.sh` de novo. Migrações são só para
frente; se uma migração nova quebrou algo, restaure o backup da madrugada (abaixo).

## Trocar o WhatsApp ou os e-mails do escritório

No painel, como ADMIN: **Escritório parceiro** (`/painel/escritorio`). Vale para o próximo
pedido, sem deploy. Enquanto estiver vazio, o formulário do site fica indisponível.

## Backups

- Diário, 03:30 UTC: `pg_dump` cifrado com **age** (chave pública na VM) direto para o Oracle
  Object Storage (`BACKUP_REMOTE`), mantendo 14 dias.
- Domingo: a mesma cópia vai para fora da Oracle (`OFFSITE_REMOTE`, ex.: Cloudflare R2 ou
  Backblaze B2), mantendo 60 dias.
- A **chave privada** do age fica fora da VM: no cofre de senhas e impressa num lugar seguro.
  Sem ela os backups não abrem. A `FIELD_ENCRYPTION_KEYS` do `.env.prod` também precisa estar
  no cofre: sem ela nome, e-mail e telefone restaurados continuam cifrados.

### Teste de restauração (todo mês)

No seu computador (docker, rclone e age instalados):

```bash
AGE_KEY_FILE=~/tetomed-backup-key.txt BACKUP_REMOTE=oci:tetomed-backups/daily \
  infrastructure/scripts/restore-test.sh
```

O script baixa o backup mais recente, decifra, restaura num Postgres **temporário** e mostra as
contagens de leads, consentimentos, auditoria e migrações. Anote aqui:

| Data | Backup | Leads | Resultado | Quem |
|---|---|---|---|---|
| 25/11/2026 | dump do ambiente de desenvolvimento (sem age/rclone) | 12 | `pg_restore` ok com triggers append-only; 47 registros de auditoria, 44 migrações | Claude (validação do procedimento) |

### Restaurar de verdade (desastre)

```bash
# copie a chave privada para a VM só durante a restauração
AGE_KEY_FILE=/root/chave.txt sudo -E /opt/tetomed/repo/infrastructure/scripts/restore.sh \
  tetomed-AAAAMMDDTHHMMSSZ.dump.age
shred -u /root/chave.txt
```

O script para o app, restaura, sobe tudo de novo e pede que você digite `RESTAURAR` antes.

## Primeiro deploy (uma vez)

1. **VM Oracle**: Ampere A1 (ARM), Ubuntu 24.04, região São Paulo. Na *security list* da VCN,
   libere 22 (só seu IP, se possível), 80 e 443.
2. `sudo REPO_URL=https://github.com/OWNER/REPO.git bash setup-vm.sh` (atualizações automáticas,
   Docker com rotação de logs, swap, age, rclone, firewall e timers).
3. `age-keygen -o tetomed-backup-key.txt` **no seu computador**; a linha `public key: age1...`
   vai em `BACKUP_AGE_RECIPIENT` (`/etc/tetomed/ops.env`); o arquivo vai para o cofre.
4. `sudo rclone config`: remote `oci` (Oracle Object Storage, provedor S3 "Other" com o endpoint
   `https://<namespace>.compat.objectstorage.sa-saopaulo-1.oraclecloud.com`) e remote `offsite`.
   Crie os buckets.
5. Preencha `.env.prod` a partir de `.env.prod.example` (gere segredos com
   `openssl rand -base64 48`; a chave Fernet com
   `python3 -c "import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`).
6. **Cloudflare**: domínio com proxy (nuvem laranja) para o IP da VM; SSL/TLS **Full (strict)**;
   "Always Use HTTPS"; WAF gerenciado ligado; regra de *rate limit* em `/api/v1/leads/`
   (ex.: 20 req/min por IP); **Turnstile**: crie um widget para o domínio, a chave pública vai na
   variável do repositório `NEXT_PUBLIC_TURNSTILE_SITE_KEY` e a secreta em
   `TURNSTILE_SECRET_KEY` no `.env.prod`.
7. Release + `deploy.sh` (seção Deploy). Depois:
   `dc exec api python manage.py bootstrap_admin` (cria o ADMIN e imprime o
   `PUBLIC_ORGANIZATION_ID`; coloque-o no `.env.prod` e rode `deploy.sh` de novo).
8. No painel: cadastre o **Escritório parceiro**. O advogado aprova os textos de autorização.
   Só então o formulário abre.
9. Monitores: UptimeRobot/Better Stack em `/health/ready/` (a cada 5 min, alerta por e-mail e
   push); healthchecks.io com período de 1 dia e tolerância de 2 h para o backup; Sentry com o
   DSN no `.env.prod`.
10. Rode o primeiro `backup.sh` na mão e um `restore-test.sh`. Anote na tabela acima.

## Manutenção que acontece sozinha

- Atualizações de segurança do Ubuntu (unattended-upgrades), com reinício às 04:00 se o kernel
  pedir; os containers voltam sozinhos.
- Dependabot abre PRs semanais (Python, npm, imagens Docker e digests do compose de produção,
  GitHub Actions). Aceitar = CI verde + release + deploy.
- Rotação de logs do Docker e do journald; lista de IPs da Cloudflare no firewall, toda semana.
- Resumo semanal por e-mail para os ADMIN (segunda, 8h), só com números.
