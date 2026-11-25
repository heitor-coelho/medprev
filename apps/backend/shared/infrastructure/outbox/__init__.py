"""Transactional Outbox (ADR-003).

Uso nos módulos:

    from shared.domain.events import DomainEvent
    from shared.infrastructure.outbox.service import publish_event

    with transaction.atomic():
        lead = Lead.objects.create(...)
        publish_event(DomainEvent(event_type="crm.lead_created",
                                  aggregate_type="lead", aggregate_id=str(lead.id)))

Consumidores ficam em `handlers.py` do módulo:

    from shared.infrastructure.outbox.consumers import event_handler

    @event_handler("crm.lead_created")
    def notify_operator(envelope: EventEnvelope) -> None: ...

A entrega é "pelo menos uma vez"; `event_handler` garante que cada handler
processa cada evento uma única vez (tabela `ProcessedEvent`).
"""
