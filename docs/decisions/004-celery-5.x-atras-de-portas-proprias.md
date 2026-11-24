# ADR-004: Celery 5.x atrás de portas próprias

- **Status:** Aceita
- **Data:** 2026-11-24

## Contexto e decisão

O framework de tasks do Django ainda precisa de um backend externo. As portas EventPublisher/TaskRunner permitem trocar depois.

## Alternativa descartada

Django Tasks nativo.

## Consequências

Revisar esta decisão se o volume, a equipe ou as exigências legais mudarem de forma relevante.
