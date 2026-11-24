# Segurança

Resumo da estratégia (seção 8 do documento de arquitetura). Itens já implementados na Sprint 1:

- Logs JSON com remoção de CPF, NIT, e-mail, telefone, tokens e segredos (`shared/utilities/logging.py`).
- Correlation ID por requisição (`X-Request-ID`), validado contra injeção de cabeçalho.
- Produção: HTTPS obrigatório, HSTS, cookies `Secure`/`HttpOnly`, CSP nativa do Django 6, `X-Frame-Options: DENY`.
- API: autenticação obrigatória por padrão, throttling anônimo e por usuário.
- Health check de prontidão sem vazamento de detalhes internos.
- CI: Bandit, pip-audit, npm audit, Gitleaks, `check --deploy`.

Próximos: MFA e RBAC (Sprint 2), outbox e idempotência (Sprint 3), consentimento (Sprint 4).
