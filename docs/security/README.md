# Segurança

Resumo da estratégia (seção 8 do documento de arquitetura). Itens já implementados na Sprint 1:

- Logs JSON com remoção de CPF, NIT, e-mail, telefone, tokens e segredos (`shared/utilities/logging.py`).
- Correlation ID por requisição (`X-Request-ID`), validado contra injeção de cabeçalho.
- Produção: HTTPS obrigatório, HSTS, cookies `Secure`/`HttpOnly`, CSP nativa do Django 6, `X-Frame-Options: DENY`.
- API: autenticação obrigatória por padrão, throttling anônimo e por usuário.
- Health check de prontidão sem vazamento de detalhes internos.
- CI: Bandit, pip-audit, npm audit, Gitleaks, `check --deploy`.

Sprint 2:

- Login em duas etapas: senha e depois TOTP. A sessão só é autenticada após o MFA, obrigatório para todos.
- Segredo TOTP cifrado no banco (Fernet com rotação de chaves); código não pode ser reutilizado (anti-replay).
- Bloqueio de 15 minutos após 5 falhas, por e-mail e por IP; respostas iguais para e-mail inexistente.
- Senhas com scrypt, mínimo de 12 caracteres; troca de senha derruba as outras sessões.
- Redefinição de senha por link de 1 hora, sem revelar se o e-mail existe.
- RBAC por papel (ADMIN, OPERATOR, LAWYER, ANALYST) sempre dentro da organização ativa; perda de vínculo corta o acesso na hora.
- Auditoria append-only: bloqueada no ORM e por trigger no PostgreSQL (UPDATE, DELETE, TRUNCATE). E-mails aparecem só como impressão digital HMAC.
- O navegador fala só com o frontend; /api é repassado ao Django (mesma origem, sem CORS, cookie HttpOnly).

Próximos: outbox e idempotência (Sprint 3), consentimento (Sprint 4).
