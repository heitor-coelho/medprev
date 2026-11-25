# HANDOFF — leia antes de qualquer coisa

Este arquivo passa o projeto para você, Claude Code, rodando no computador do Heitor (Windows).
O trabalho até aqui foi feito em outra sessão do Claude. Leia este arquivo inteiro e depois o
`CLAUDE.md`. Em seguida, faça a **Tarefa 1** abaixo.

---

## 1. Quem é quem e qual é o negócio

- **Heitor Coelho** (usuário, desenvolvedor) e **Vitor** são sócios na operação tecnológica.
- O Vitor tem parceria com um **escritório de advocacia**. Os advogados identificaram que médicos
  com vários vínculos (hospitais, clínicas, contribuinte individual) podem ter recolhido INSS acima
  do teto e, em alguns casos, ter direito a restituição.
- A plataforma atrai médicos com **conteúdo educativo**, recebe quem **pede contato
  espontaneamente**, organiza os dados e documentos e **encaminha ao escritório**, que faz toda a
  análise jurídica, a contratação e o processo.
- O Heitor quer que a plataforma registre **quem foi captado por ela**, com origem, data e
  autorizações, para ter prova de quem veio por esse canal.

### Alerta sobre o acordo de remuneração (já comunicado ao Heitor)

O acordo verbal é de 5% sobre o valor de cada caso, dividido entre Heitor e Vitor. O Estatuto da
Advocacia (Lei 8.906/94, art. 34, III e IV) proíbe o advogado de pagar "agenciador de causas" com
participação nos honorários e de captar causas por terceiros, e a Justiça já declarou nulos
contratos assim. Foi sugerido a eles consultar um advogado independente e considerar um contrato
de **valor fixo** por serviço de tecnologia e marketing ou licença do software.

**Por isso: não implemente comissão, percentual, split de honorários ou relatório de valores a
receber por cliente.** Se o Heitor pedir, lembre do alerta e peça confirmação de que o modelo foi
validado por advogado.

### O que pode e o que não pode ser coletado

- Pode: dados de quem preencheu o formulário e autorizou; métricas **agregadas** de visitas
  (por dia, origem, campanha, UF).
- Não pode: identificar visitantes que não deixaram dados; comprar listas; scraping de telefones
  ou WhatsApp; mandar mensagem sem consentimento; transformar dados públicos (CNES, Receita) em leads.

---

## 2. Requisitos do produto (resumo do prompt mestre original)

Módulos em `apps/backend/modules/`:

| Módulo | Responsabilidade |
| --- | --- |
| accounts | login, MFA, sessões, papéis ADMIN / OPERATOR / LAWYER / ANALYST, gestão de usuários |
| organizations | operação, escritórios, clínicas, hospitais, entidades; isolamento por organização |
| audit | trilha append-only de ações relevantes |
| consent | finalidade, canal, versão do texto, data, origem, evidência, revogação, preferências |
| acquisition | landing pages, formulários, campanhas, UTM, conversões, aprovação jurídica de campanhas |
| crm | pipeline, Kanban, filtros, histórico, responsáveis, notas, notificações internas |
| assessments | questionário preliminar (não emite parecer nem elegibilidade) |
| documents | upload seguro de CNIS, comprovantes, contracheques, informes, documentos de vínculo |
| communications | WhatsApp Business Platform oficial e e-mail transacional, com bloqueio por consentimento |
| legal_workflow | escritório recebe casos, pede documentos, registra análise e conclusão (decisão humana) |
| market_intelligence | importação de dados públicos autorizados, normalização, deduplicação, estatísticas geográficas |
| analytics | dashboard agregado: visitantes, leads, origem, conversão, custo por interessado, por UF, tempos |

Pipeline do CRM (13 estágios): Novo interessado → Manifestou interesse → Aguardando contato
solicitado → Em atendimento administrativo → Pré-qualificação concluída → Aguardando documentação →
Documentação recebida → Encaminhado ao escritório → Em análise jurídica → Análise concluída →
Contratação formalizada → Sem viabilidade identificada → Encerrado.

Questionário preliminar: possui mais de um vínculo? trabalha ou trabalhou em estabelecimentos
diferentes? tem contribuições como contribuinte individual? qual período quer verificar? tem acesso
ao CNIS? deseja solicitar avaliação do escritório?

Consentimento: autorização de WhatsApp **específica, destacada e separada**; nenhuma caixa
pré-marcada; acesso ao conteúdo educativo nunca condicionado a autorização de publicidade.

API em `/api/v1/` (já existem os de auth, users, organizations/current, audit):

```
POST /leads/  GET /leads/  GET|PATCH /leads/{id}/
POST /consents/  GET /consents/{id}/  POST /consents/{id}/revoke/
POST /assessments/  GET /assessments/{id}/
POST /documents/upload/  GET /documents/{id}/
GET|POST /campaigns/  PATCH /campaigns/{id}/approve/
GET /analytics/overview/ | /acquisition/ | /conversion/
POST /webhooks/whatsapp/   (validar assinatura)
```

Critérios de aceite do MVP:
1. Médico acessa a landing page. 2. Solicita informações voluntariamente. 3. Sistema registra a
origem. 4. Registra preferências e autorizações. 5. CRM recebe o lead. 6. Operador acompanha o
atendimento. 7. Escritório acessa os dados autorizados. 8. Documentos enviados com segurança.
9. Etapas registradas. 10. Dashboard com indicadores. 11. WhatsApp confirma solicitações autorizadas.
12. Mensagens sem autorização são bloqueadas. 13. Campanhas exigem aprovação jurídica.
14. Auditoria registra operações relevantes.

Normas a respeitar: LGPD, Estatuto da Advocacia, Código de Ética da OAB, Provimento 205/2021 da OAB
(em revisão no Conselho Federal), políticas da Meta, Marco Civil da Internet.

---

## 3. Decisões já tomadas

- **Stack verificada em nov/2026:** Python 3.14, Django 6.1.x, DRF 3.18, Celery 5.7, PostgreSQL 18,
  Next.js 16.4, Node 22. Migrar para Django 6.2 LTS quando sair (2027). E-mail usa `MAILERS`
  (Django 6.1), configurado por `EMAIL_URL`.
- **Infra do MVP sem custo:** uma VM Oracle Cloud Always Free (ARM, 2 OCPU / 12 GB, região São Paulo)
  rodando tudo em Docker Compose, Cloudflare gratuito na frente, Brevo gratuito para e-mail.
  Imagens precisam funcionar em arm64.
- **Marca pública:** TetoMed por padrão (`BRAND_NAME`), ainda sujeita a checagem no Registro.br,
  no INPI e aprovação do advogado. "MedPrev" é só nome interno.
- **Fase 5 (inteligência de mercado) fica depois do MVP.**
- Os 12 ADRs estão em `docs/decisions/`. O documento completo de arquitetura (Fase 0) está em
  https://claude.ai/artifact/LJ1q5CaPBEAkMHiUy2xnvP.

---

## 4. O que já está pronto

**Sprint 1 — fundação:** monorepo, settings por ambiente, Celery, health checks (`/health/live/`,
`/health/ready/`), correlation ID, logs JSON sem PII, base `BaseModel` com UUID v7, 12 módulos com
`public.py`/`events.py`, Next.js com áreas pública e painel, Docker Compose, CI no GitHub Actions,
ADRs e ERD.

**Sprint 2 — acesso:** usuário por e-mail; login em duas etapas com TOTP obrigatório (segredo cifrado,
anti-replay); bloqueio após 5 falhas; redefinição de senha; refresh de sessão; troca de organização;
gestão de membros por ADMIN; `bootstrap_admin`; auditoria append-only (ORM + trigger PostgreSQL);
criptografia de campo com rotação (`shared/infrastructure/crypto.py`); telas de login com QR code,
redefinição de senha e painel inicial; `src/proxy.ts` protege `/painel`.

Testes: 63 passando em SQLite e PostgreSQL. Lint, mypy strict, import-linter, bandit, build do
frontend e `check --deploy`: verdes. Fluxo de login testado no navegador com Playwright
(`tests/e2e/login_mfa_flow.py`).

---

## 5. Pendências conhecidas

- `docker compose up --build` **nunca foi executado** (a sessão anterior não tinha Docker).
- Imagens Docker e GitHub Actions usam tags gerais; fixar por digest/SHA antes de produção.
- Sem object storage local no Compose (entra na Sprint 8).
- Gitleaks em repositório de organização precisa de `GITLEAKS_LICENSE`.
- O Heitor ainda não escolheu definitivamente a marca nem registrou domínio.

---

## 6. Tarefa 1 (faça agora)

1. Confira se o Docker Desktop está rodando. Se não houver `.env`, copie de `.env.example` e gere
   valores fortes para `DJANGO_SECRET_KEY`, senhas e `FIELD_ENCRYPTION_KEYS`
   (`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`,
   ou gere dentro do container da API). Nunca commite o `.env`.
2. Rode `docker compose up --build`. Corrija o que falhar e explique cada correção ao Heitor
   em linguagem simples.
3. Rode `migrate` e `bootstrap_admin` com o e-mail do Heitor. Mostre onde ver o link (Mailpit em
   http://localhost:8025) e guie o primeiro login com MFA em http://localhost:3000/painel/login.
4. Rode os testes e checagens do `CLAUDE.md` e faça commit das correções.
5. Se o projeto ainda não estiver no GitHub, pergunte se ele quer criar o repositório (privado).

## 7. Tarefa 2 — Sprint 3 (depois de o Docker funcionar)

- `shared/infrastructure/outbox/`: model `OutboxEvent` (id UUID v7, aggregate_type, aggregate_id,
  event_type, payload JSON sem PII, status PENDING/PUBLISHED/FAILED/DEAD, attempts, available_at,
  last_error truncado, created_at) com índice parcial em `status = 'PENDING'`.
- Função `publish_event(event)` que só grava dentro da transação corrente (`transaction.atomic`).
- Relay: tarefa Celery Beat a cada poucos segundos, `select_for_update(skip_locked=True)` em lote,
  publica no RabbitMQ (fila quorum), marca PUBLISHED; falha → backoff exponencial com jitter em
  `available_at`; após N tentativas → DEAD + alerta em log + auditoria.
- Consumidores idempotentes: tabela `ProcessedEvent(event_id, handler)` única; decorator que ignora
  repetição.
- Middleware/decorator `Idempotency-Key` para POST públicos: guarda hash da requisição e resposta
  por 24 h; mesma chave com corpo diferente → 422.
- Portas `EventPublisher` e `TaskRunner` (ADR-004) para não acoplar os módulos ao Celery.
- Testes: evento não é publicado se a transação faz rollback; broker fora do ar não impede gravar;
  retry e DEAD; idempotência de consumidor; `Idempotency-Key` com repetição e com corpo diferente.

---

## 8. Como trabalhar com o Heitor

- Responda em **português**, de forma direta e sem jargão desnecessário; ele às vezes se perde no
  contexto, então explique o "porquê" em uma frase.
- Uma sprint por vez. Ao fim de cada uma: testes, lint, mypy e build verdes; commit com mensagem
  clara; resumo curto do que foi feito, decisões tomadas e pendências.
- Não invente integrações, versões ou dados de médicos. Use dados fictícios em desenvolvimento.
- Antes de qualquer coisa juridicamente duvidosa (captação ativa, mensagens não solicitadas,
  remuneração por caso), pare e avise.
