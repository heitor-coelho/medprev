"""Consumidores de eventos (outbox) do CRM."""

from uuid import UUID

from modules.documents.events import SCANNED
from shared.domain.events import EventEnvelope
from shared.infrastructure.outbox.consumers import event_handler

from .workflow import document_received


@event_handler(SCANNED)
def lead_document_received(envelope: EventEnvelope) -> None:
    p = envelope.payload
    if p.get("status") != "CLEAN":
        return
    document_received(UUID(p["organization_id"]), UUID(p["lead_id"]), str(p.get("kind", "")))
