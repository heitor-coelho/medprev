# ADR-005: UUID v7 como chave primária

- **Status:** Aceita
- **Data:** 2026-11-24

## Contexto e decisão

Ordenação temporal ajuda os índices e não expõe contagem. Python 3.14 gera UUID v7 nativamente (`uuid.uuid7`).

## Alternativa descartada

UUID v4 ou bigint.

## Consequências

Revisar esta decisão se o volume, a equipe ou as exigências legais mudarem de forma relevante.
