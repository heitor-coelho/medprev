# ADR-001: Modular monolith com fronteiras verificadas

- **Status:** Aceita
- **Data:** 2026-11-24

## Contexto e decisão

Equipe pequena, domínio em descoberta e transações entre módulos simples. Fronteiras checadas por import-linter e por `tests/test_architecture.py`: um módulo só importa `public.py` e `events.py` de outro.

## Alternativa descartada

Microsserviços.

## Consequências

Revisar esta decisão se o volume, a equipe ou as exigências legais mudarem de forma relevante.
