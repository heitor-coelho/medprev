# CLAUDE.md — contexto do projeto

> Primeira vez aqui? Leia `HANDOFF.md` antes de tudo: tem o histórico, o negócio e a tarefa inicial.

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
```

## Status

- Sprint 1 (fundação) e Sprint 2 (login com MFA, RBAC, organizações, auditoria): concluídas, 63 testes.
- `docker compose up` ainda não foi executado de ponta a ponta; validar primeiro.

## Próximas sprints

3. Transactional Outbox (`outbox_event`, relay Celery Beat com `SKIP LOCKED`, consumidores
   idempotentes via `processed_event`, retry com backoff, DLQ) e `Idempotency-Key` nos POST públicos.
4. Consentimento (textos versionados, registro append-only por finalidade e canal, revogação) e
   campanhas com aprovação jurídica.
5. Landing pública, formulário com caixas separadas e desmarcadas, UTM/atribuição, anti-spam.
6–7. CRM (pipeline de 13 estágios, Kanban), questionário preliminar, encaminhamento ao escritório.
8–9. Documentos (upload pré-assinado, antivírus, URLs de 60 s) e comunicação (WhatsApp Cloud API
   oficial, e-mail, webhooks assinados, `CommunicationGateway` com bloqueio por consentimento).
10. Dashboard agregado (fim do MVP). Depois: inteligência de mercado, observabilidade, produção.

Trabalhe uma sprint por vez: testes, lint, mypy e build verdes antes de commitar.
