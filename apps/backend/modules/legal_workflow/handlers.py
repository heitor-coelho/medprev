"""Consumidores de eventos (outbox): abre o caso quando o lead é encaminhado."""

from uuid import UUID

from modules.crm.events import STAGE_CHANGED
from modules.documents.events import SCANNED
from shared.domain.events import EventEnvelope
from shared.infrastructure.operation_mode import is_auto
from shared.infrastructure.outbox.consumers import event_handler

from .services import document_received, open_case


@event_handler(STAGE_CHANGED)
def open_case_when_forwarded(envelope: EventEnvelope) -> None:
    # No modo automático o escritório atende fora do sistema: não abre caso.
    if envelope.payload.get("to") != "FORWARDED" or is_auto():
        return
    open_case(UUID(envelope.payload["organization_id"]), UUID(envelope.aggregate_id))


@event_handler(SCANNED)
def case_document_received(envelope: EventEnvelope) -> None:
    if envelope.payload.get("status") != "CLEAN":
        return
    document_received(UUID(envelope.payload["lead_id"]), str(envelope.payload.get("kind", "")))
