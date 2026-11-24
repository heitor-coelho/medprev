# ADR-003: Transactional Outbox no PostgreSQL

- **Status:** Aceita
- **Data:** 2026-11-24

## Contexto e decisão

O evento é gravado na mesma transação da mudança; um relay (Celery Beat) publica no RabbitMQ com retry, backoff e DLQ. Operações internas não dependem do broker estar no ar.

## Alternativa descartada

Publicar direto no broker dentro da requisição.

## Consequências

Revisar esta decisão se o volume, a equipe ou as exigências legais mudarem de forma relevante.
