"""Consumidores de eventos (outbox) do CRM."""

from uuid import UUID

from modules.documents.events import SCANNED
from shared.domain.events import EventEnvelope
from shared.infrastructure.operation_mode import is_auto
from shared.infrastructure.outbox.consumers import event_handler

from . import automation
from .events import LEAD_CREATED, LEAD_RESUBMITTED
from .workflow import document_received


@event_handler(SCANNED)
def lead_document_received(envelope: EventEnvelope) -> None:
    p = envelope.payload
    if p.get("status") != "CLEAN":
        return
    document_received(UUID(p["organization_id"]), UUID(p["lead_id"]), str(p.get("kind", "")))


@event_handler(LEAD_CREATED)
def auto_forward_new_lead(envelope: EventEnvelope) -> None:
    """Modo automático: encaminha e avisa o escritório. Erro de e-mail volta ao outbox."""
    if not is_auto():
        return
    org, lead = UUID(envelope.payload["organization_id"]), UUID(envelope.aggregate_id)
    if automation.forward(org, lead) in (automation.Forward.MOVED, automation.Forward.ALREADY):
        automation.email_law_firm(org, lead)


@event_handler(LEAD_RESUBMITTED)
def auto_forward_resubmitted(envelope: EventEnvelope) -> None:
    """Pedido antigo ainda parado (ex.: veio do modo assistido): encaminha uma vez só."""
    if not is_auto():
        return
    org, lead = UUID(envelope.payload["organization_id"]), UUID(envelope.aggregate_id)
    if automation.forward(org, lead) == automation.Forward.MOVED:
        automation.email_law_firm(org, lead)
