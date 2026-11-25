# CLAUDE.md — contexto do projeto

> Leia a **seção 0 do `HANDOFF.md`** (modo automático, 25/11/2026): ela define o escopo atual.

MedPrev é o **nome interno**. A marca pública vem de `BRAND_NAME` (padrão TetoMed; ADR-012),
porque já existe uma empresa de saúde chamada Medprev.

## O que é

Plataforma que leva conteúdo educativo a médicos sobre contribuições ao INSS acima do teto
(múltiplos vínculos), recebe manifestações **espontâneas** de interesse, organiza o CRM e os
documentos e encaminha os casos a um escritório de advocacia parceiro. O escritório faz toda
a análise jurídica.

## Regras inegociáveis

- Nenhuma conclusão jurídica automática, estimativa de valor ou promessa de resultado.
- Nenhuma mensagem sem consentimento válido para aquele canal e finalidade (bloqueio técnico).
- Lead só nasce de formulário preenchido pelo próprio médico. Dados de mercado (CNES etc.)
  nunca viram lead.
- Campanha só é publicada com aprovação registrada de um advogado.
- **Não implementar comissão, percentual por cliente ou divisão de honorários.** O modelo de
  remuneração ainda não foi validado (Estatuto da Advocacia, art. 34, III e IV).
- Nenhum dado pessoal em log (CPF, NIT, e-mail, telefone, tokens). Use `shared/utilities/logging.py`.
- Auditoria só via `modules.audit.public.record`.
- Evento de domínio só via `shared.infrastructure.outbox.service.publish_event`, dentro de
  `transaction.atomic()`, com payload sem dados pessoais (é verificado). Consumidores em
  `<módulo>/handlers.py` com `@event_handler`. Tarefas pelo nome com
  `shared.infrastructure.celery_adapters.enqueue_on_commit`, nunca `.delay()` direto.
- Consentimento só via `modules.consent.public` (`grant`, `revoke`, `active_grant`). Toda comunicação
  precisa do registro retornado por `active_grant`; sem ele, não envia. Texto de autorização só vale
  aprovado por advogado, e texto aprovado nunca muda (nova versão).
- Atribuição de origem só conta campanha de `modules.acquisition.public.approved_campaign`
  (aprovada por advogado e sem alteração depois da aprovação).
- Mensagem a médico só por `modules.communications.public.request` (modelos em
  `communications/templates.py`, sem promessa de valor). Nunca chame e-mail ou WhatsApp direto.
- Documento só sai do sistema por `documents.services.download_url` (link de 60 s, registrado).
  Armazenamento e antivírus via portas (`shared/infrastructure/storage.py`, `antivirus.py`).
- Tabela append-only nova: herde `shared.infrastructure.append_only.AppendOnlyModel` e adicione
  `append_only_trigger("tabela")` na migration.
- POST público novo leva `@idempotent` (`shared.infrastructure.idempotency.decorators`).

## Arquitetura

- Backend: Django 6.1 + DRF, Python 3.14, modular monolith em `apps/backend/modules/`.
  Um módulo só importa `public.py` e `events.py` de outro (verificado em `tests/test_architecture.py`
  e por `lint-imports`).
- Frontend: Next.js 16 (App Router, Tailwind). `/api/*` é repassado ao Django via rewrite
  (mesma origem, sessão por cookie HttpOnly + CSRF). Área pública em `(public)`, painel em `(admin)/painel`.
  Antes de mexer no Next, leia `apps/frontend/node_modules/next/dist/docs/` (há mudanças de API na v16,
  ex.: `middleware` agora é `proxy.ts`).
- PostgreSQL 18, RabbitMQ, Redis, Celery 5.7. UUID v7 nas chaves. Infra do MVP: VM Oracle Always Free
  em São Paulo + Cloudflare (ADR-011).
- Decisões: `docs/decisions/`. ERD: `docs/architecture/erd.md`.

## Comandos

```bash
# backend (apps/backend)
uv sync
uv run pytest                      # SQLite em memória
DATABASE_URL=postgres://... uv run pytest   # PostgreSQL real
uv run ruff check . && uv run ruff format --check . && uv run mypy . && uv run lint-imports
uv run bandit -q -r config shared modules -x "*/tests/*"

# frontend (apps/frontend)
npm run lint && npm run typecheck && npm run build

# tudo
docker compose up --build
docker compose exec api python manage.py bootstrap_admin --org-name X --email Y --name Z
docker compose exec api python manage.py seed_consent_texts --org-id <id>   # rascunhos p/ o advogado
docker compose exec api python manage.py seed_demo_user   # só DEBUG: operador fictício (senha + MFA)
docker compose exec api python manage.py seed_demo        # só DEBUG: leads fictícios
```

### No Windows do Heitor (sem Python nem node_modules no host)

O `next dev` no Docker não percebe alterações feitas no Windows: depois de mudar o frontend,
rode `docker compose restart frontend` (ou ative o compartilhamento sincronizado do Docker Desktop).

Rode tudo dentro dos containers:

```bash
docker compose exec -T api pytest -q -p no:cacheprovider                                  # PostgreSQL
docker compose exec -T -e DATABASE_URL=sqlite://:memory: api pytest -q -p no:cacheprovider  # SQLite
docker compose exec -T api sh -c 'ruff check . && ruff format --check . && mypy . && lint-imports && bandit -q -r config shared modules -x "*/tests/*"'
docker compose exec -T frontend sh -c 'npm run lint && npm run typecheck && npm run build'
```

- A porta 3000 costuma estar ocupada por outro projeto: o `.env` local usa `FRONTEND_PORT=3001`
  e `PANEL_BASE_URL=http://localhost:3001` (o CSRF de desenvolvimento segue `PANEL_BASE_URL`).
- Armazenamento local: SeaweedFS (porta 8333) e ClamAV (serviço `antivirus`, leva alguns minutos
  para baixar a base e usa ~1,5 GB de RAM). Dê ao Docker Desktop pelo menos 6 GB de memória.
- Se o RabbitMQ não subir com `.erlang.cookie: eacces`, o cookie do volume ficou com dono root:
  `docker run --rm -v medprev_rabbitmq_data:/v alpine chown 100:101 /v/.erlang.cookie`.

## Status

- Sprint 1 (fundação) e Sprint 2 (login com MFA, RBAC, organizações, auditoria): concluídas.
- Sprint 3 (outbox, consumidores idempotentes, Idempotency-Key, portas EventPublisher/TaskRunner):
  concluída. Validada com RabbitMQ real, inclusive com o broker fora do ar.
- Sprint 4 (consentimento versionado e append-only, link do titular, campanhas com aprovação
  jurídica presa ao conteúdo): concluída.
- Sprint 5 (landing v3 real, formulário público com lead cifrado, autorizações com os textos
  aprovados, atribuição por campanha aprovada, anti-spam, páginas de privacidade e de
  autorizações): concluída, 125 testes. O formulário só abre depois que o advogado aprovar os 4
  textos (`seed_consent_texts` cria os rascunhos). Corrigido: frontend no Docker agora repassa
  /api para o serviço `api` (API_INTERNAL_URL).
- Sprint 6 (CRM: funil de 13 etapas com regras por papel em `crm/pipeline.py`, histórico
  append-only com notas cifradas, responsável, auditoria de abertura de ficha, advogado só vê
  encaminhados com autorização; painel com menu e Kanban em /painel/leads): concluída.
- Sprint 7 (questionário preliminar versionado, sem parecer; pré-qualificação exige questionário e
  encaminhar exige "quer a avaliação"; caso do escritório aberto pelo outbox ao encaminhar, com
  pedidos de documentos e conclusão justificada append-only; telas Textos de autorização,
  Campanhas e Casos): concluída.
- Sprint 8 (documentos: link de envio do médico em /enviar#token, upload direto ao S3 por URL
  assinada, conferência do tipo real + SHA-256 + ClamAV antes de liberar, quarentena, download
  por link de 60 s com registro de acesso append-only; documento limpo move o lead de
  "Aguardando documentação" e devolve o caso do escritório à análise): concluída.
- Sprint 9 (comunicação: CommunicationGateway em `communications.public.request` confere a
  autorização na hora do pedido e de novo no envio; e-mail e WhatsApp Cloud API por modelos;
  confirmação automática do pedido; link de documentos pelo canal autorizado; webhook com
  assinatura, status e "SAIR" revogando o WhatsApp; notificações internas com sino): concluída,
  183 testes. Sem credenciais da Meta, o WhatsApp usa um enviador falso que não envia nada.
- Sprint 10 (indicadores agregados: visitas contadas sem cookie nem IP, robôs fora; leads por dia,
  campanha, UF e origem; encaminhados; funil; custo por lead com investimento mensal por campanha;
  tela /painel/indicadores): concluída, 188 testes.
- Sprint 11 (modo automático: `OPERATION_MODE` com rotas manuais em 404 via `AssistedOnly`,
  protocolo único, contato do escritório editável pelo ADMIN, POST do formulário devolve
  `protocol` e `whatsapp_url` sem dado pessoal, encaminhamento e e-mail ao escritório pelo outbox
  só com `LAW_FIRM_SHARING`, retorno "Contratou/Não seguiu" por link assinado, Captados com CSV
  sem contato e auditado, resumo semanal agregado): concluída. Testes antigos rodam em
  `assisted` (settings de teste); os do modo automático ligam `auto` no próprio teste.
- Sprint 12 (produção sem babá: `infrastructure/production` com compose por digest, Caddy atrás
  da Cloudflare, firewall só Cloudflare, scripts de deploy/backup cifrado com age/restauração/
  alertas ntfy, timers systemd, Sentry sem PII em `shared/infrastructure/observability.py`,
  Turnstile no formulário, Dependabot, workflow `release` para o GHCR, runbook
  `docs/operacao.md`): concluída. Stack de produção validada localmente (rotas, health, CSRF,
  reinício automático, dump/restore). O deploy real depende da VM, domínio e contas do Heitor.
- `docker compose up --build` validado de ponta a ponta em 24/11/2026 (Windows, Docker Desktop 29): 8 serviços saudáveis, migrações e `bootstrap_admin` ok.

## Próximas sprints

Escopo atual: **modo automático** (seção 0 do `HANDOFF.md`). O sistema capta, grava com protocolo,
leva o médico ao WhatsApp do escritório e avisa o escritório por e-mail, sem ninguém operando.

Sprints 11 e 12 concluídas. Próximo passo é operacional (seguir "Primeiro deploy" em
`docs/operacao.md`) e depende de pessoas: VM Oracle, domínio, Cloudflare, SMTP, aprovação dos
textos pelo advogado e cadastro do escritório no painel.

Fora de escopo agora: inteligência de mercado, WhatsApp Cloud API para o médico, CRM operado por
equipe, documentos pelo médico (código existente fica desligado, não apagar).

Trabalhe uma sprint por vez: testes, lint, mypy e build verdes antes de commitar.
