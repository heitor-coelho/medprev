"""Auditoria de eventos de infraestrutura que `shared` não pode gravar sozinho."""

from typing import Any

from django.dispatch import receiver

from shared.infrastructure.outbox.signals import event_dead

from .public import record


@receiver(event_dead, dispatch_uid="audit.outbox_event_dead")
def audit_outbox_event_dead(
    sender: Any, event_id: str, event_type: str, attempts: int, **kwargs: Any
) -> None:
    record(
        "outbox.event_dead",
        entity_type="outbox_event",
        entity_id=event_id,
        metadata={"event_type": event_type, "attempts": attempts},
    )
