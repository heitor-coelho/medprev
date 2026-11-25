# ADR-003: Transactional Outbox no PostgreSQL

- **Status:** Aceita
- **Data:** 2026-11-24

## Contexto e decisão

O evento é gravado na mesma transação da mudança; um relay (Celery Beat) publica no RabbitMQ com retry, backoff e DLQ. Operações internas não dependem do broker estar no ar.

## Alternativa descartada

Publicar direto no broker dentro da requisição.

## Consequências

Revisar esta decisão se o volume, a equipe ou as exigências legais mudarem de forma relevante.

## Implementação (Sprint 3)

- Código em `apps/backend/shared/infrastructure/outbox/`. Status: PENDING → PUBLISHED; falha →
  FAILED com `available_at` adiado (backoff exponencial com jitter, base 5 s, teto 1 h); após
  `OUTBOX_MAX_ATTEMPTS` (padrão 10) → DEAD, log de erro e registro em auditoria.
- O relay publica cada evento como mensagem da tarefa `outbox.deliver` na fila padrão (quorum).
- **A "DLQ" é o próprio banco:** se um consumidor falhar, o evento volta para FAILED e o relay
  reenvia depois; os handlers que já tinham processado são pulados (`ProcessedEvent`). Assim não
  dependemos de mensagens com atraso no RabbitMQ, que filas quorum não suportam bem.
- Entrega "pelo menos uma vez": todo consumidor precisa ser idempotente (`@event_handler` garante).
- Evento DEAD não volta sozinho; reprocessar é decisão humana (ferramenta de reenvio fica para a
  fase de observabilidade).
