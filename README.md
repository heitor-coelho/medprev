# MedPrev (nome interno)

Plataforma de informação, aquisição ética e gestão de oportunidades previdenciárias para médicos.
A marca pública é configurável (`BRAND_NAME`, padrão **TetoMed**; ver ADR-012).

## Estrutura

```
apps/backend    Django 6.1 + DRF, modular monolith (Python 3.14)
apps/frontend   Next.js 16, App Router, Tailwind (áreas (public) e (admin)/painel)
infrastructure  Dockerfiles, nginx, monitoramento, scripts
docs            arquitetura, ADRs, segurança, API
```

## Rodando localmente

Requisitos: Docker com Compose v2.

```bash
cp .env.example .env          # troque as senhas
docker compose up --build
```

| Serviço | Endereço |
| --- | --- |
| Frontend | http://localhost:3000 |
| API (health) | http://localhost:8000/health/live/ |
| Documentação da API | http://localhost:8000/api/v1/docs/ |
| RabbitMQ (gestão) | http://localhost:15672 |
| Mailpit (e-mails de teste) | http://localhost:8025 |

Sem Docker, só o backend:

```bash
cd apps/backend
uv sync
uv run pytest           # roda sem PostgreSQL/Redis/RabbitMQ (settings de teste)
```

## Qualidade

Backend: `ruff`, `mypy --strict`, `lint-imports`, `pytest`, `bandit`, `pip-audit`.
Frontend: `npm run lint`, `npm run typecheck`, `npm run build`.
Tudo roda no GitHub Actions (`.github/workflows/ci.yml`).

## Regras do projeto

- Um módulo só importa `public.py` e `events.py` de outro módulo (verificado em teste).
- Nenhum dado pessoal (CPF, NIT, e-mail, telefone, tokens) vai para log.
- Nenhuma mensagem sai sem consentimento válido para canal e finalidade.
- Nenhuma conclusão jurídica automática, valor estimado ou promessa de resultado.
- Imagens de produção fixadas por digest; nunca `latest`.

Decisões de arquitetura: [docs/decisions](docs/decisions/README.md).
