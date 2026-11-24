# ADR-006: Sessão por cookie HttpOnly + CSRF no painel

- **Status:** Aceita
- **Data:** 2026-11-24

## Contexto e decisão

Menos superfície para XSS e revogação imediata. JWT só para integrações máquina a máquina, se surgirem.

## Atualização (Sprint 2)

O frontend repassa `/api/*` para o Django (rewrite do Next.js). Para o navegador, painel e API
têm a mesma origem: o cookie de sessão é `HttpOnly`, o CSRF usa cabeçalho `X-CSRFToken` e não há CORS.
A sessão só é criada depois do MFA; até lá a sessão guarda apenas o usuário pendente por 5 minutos.

## Alternativa descartada

JWT no navegador.

## Consequências

Revisar esta decisão se o volume, a equipe ou as exigências legais mudarem de forma relevante.
