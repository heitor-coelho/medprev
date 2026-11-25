"""Consumidores de eventos (outbox): confirmações ao médico e avisos à equipe."""

from uuid import UUID

from modules.crm.events import LEAD_CREATED
from modules.crm.public import lead_owner
from modules.documents.events import SCANNED
from modules.legal_workflow.events import CONCLUDED
from shared.domain.events import EventEnvelope
from shared.infrastructure.operation_mode import is_auto
from shared.infrastructure.outbox.consumers import event_handler

from .models import Notification
from .services import notify, request


@event_handler(LEAD_CREATED)
def confirm_request(envelope: EventEnvelope) -> None:
    """Confirma o pedido por e-mail e, se autorizado, por WhatsApp (critério 11).

    Só no modo assistido: no automático nenhuma mensagem ativa vai ao médico.
    """
    if is_auto():
        return
    org, lead = UUID(envelope.payload["organization_id"]), UUID(envelope.aggregate_id)
    request(org, lead, "EMAIL", "request_received")
    request(org, lead, "WHATSAPP", "request_received")  # sem autorização: bloqueado e auditado


@event_handler(LEAD_CREATED)
def notify_new_lead(envelope: EventEnvelope) -> None:
    notify(
        UUID(envelope.payload["organization_id"]),
        Notification.Kind.NEW_LEAD,
        UUID(envelope.aggregate_id),
    )


@event_handler(SCANNED)
def notify_document(envelope: EventEnvelope) -> None:
    p = envelope.payload
    if p.get("status") != "CLEAN":
        return
    org, lead = UUID(p["organization_id"]), UUID(p["lead_id"])
    notify(org, Notification.Kind.DOCUMENT_RECEIVED, lead, lead_owner(org, lead))


@event_handler(CONCLUDED)
def notify_conclusion(envelope: EventEnvelope) -> None:
    p = envelope.payload
    if "organization_id" not in p:
        return
    org, lead = UUID(p["organization_id"]), UUID(p["lead_id"])
    notify(org, Notification.Kind.CASE_CONCLUDED, lead, lead_owner(org, lead))
