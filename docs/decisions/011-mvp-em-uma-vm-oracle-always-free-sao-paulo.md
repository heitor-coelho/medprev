# ADR-011: MVP em uma VM Oracle Always Free (São Paulo)

- **Status:** Aceita (24/11/2026)
- **Data:** 2026-11-24

## Contexto e decisão

Custo zero no MVP. PostgreSQL, RabbitMQ e Redis rodam em containers na mesma VM ARM (2 OCPU, 12 GB); Cloudflare gratuito na frente. Migrar para serviços gerenciados é só trocar URLs. Riscos: ponto único de falha e capacidade da região; mitigados com backup diário e cópia fora da Oracle.

## Alternativa descartada

Serviços gerenciados pagos desde o início.

## Consequências

Revisar esta decisão se o volume, a equipe ou as exigências legais mudarem de forma relevante.
