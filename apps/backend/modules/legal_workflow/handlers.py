"""Consumidores de eventos (outbox): abre o caso quando o lead é encaminhado."""

from uuid import UUID

from modules.crm.events import STAGE_CHANGED
from shared.domain.events import EventEnvelope
from shared.infrastructure.outbox.consumers import event_handler

from .services import open_case


@event_handler(STAGE_CHANGED)
def open_case_when_forwarded(envelope: EventEnvelope) -> None:
    if envelope.payload.get("to") != "FORWARDED":
        return
    open_case(UUID(envelope.payload["organization_id"]), UUID(envelope.aggregate_id))
