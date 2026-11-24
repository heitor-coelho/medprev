# ADR-002: Camadas completas só onde há regra de negócio

- **Status:** Aceita
- **Data:** 2026-11-24

## Contexto e decisão

consent, crm, documents, communications e legal_workflow recebem domain/application/infrastructure/presentation. Os demais começam com models, services, api e tests.

## Alternativa descartada

Clean Architecture em todos os módulos.

## Consequências

Revisar esta decisão se o volume, a equipe ou as exigências legais mudarem de forma relevante.
