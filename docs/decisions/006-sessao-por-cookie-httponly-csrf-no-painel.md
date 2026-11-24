# ADR-006: Sessão por cookie HttpOnly + CSRF no painel

- **Status:** Aceita
- **Data:** 2026-11-24

## Contexto e decisão

Menos superfície para XSS e revogação imediata. JWT só para integrações máquina a máquina, se surgirem.

## Alternativa descartada

JWT no navegador.

## Consequências

Revisar esta decisão se o volume, a equipe ou as exigências legais mudarem de forma relevante.
