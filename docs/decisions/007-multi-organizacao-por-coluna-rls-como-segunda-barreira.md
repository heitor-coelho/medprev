# ADR-007: Multi-organização por coluna + RLS como segunda barreira

- **Status:** Aceita
- **Data:** 2026-11-24

## Contexto e decisão

`organization_id` em todo dado operacional, manager padrão que filtra pela organização do usuário, e Row-Level Security do PostgreSQL na Fase 7.

## Alternativa descartada

Schema por organização.

## Consequências

Revisar esta decisão se o volume, a equipe ou as exigências legais mudarem de forma relevante.
