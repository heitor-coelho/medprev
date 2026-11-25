"""CommunicationGateway: o único caminho para mandar mensagem a um médico.

1. Pedido: confere a autorização (finalidade + canal). Sem ela, bloqueia e audita.
2. Envio (tarefa): confere DE NOVO; se foi revogada no meio do caminho, cancela.
3. Falha temporária: tenta de novo com espera crescente; falha definitiva avisa a equipe.
"""

import json
import logging
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from modules.audit.public import record as audit
from modules.consent.public import active_grant, make_preferences_token
from modules.crm.public import lead_contact
from shared.infrastructure.celery_adapters import enqueue_on_commit

from .models import Communication, Notification
from .senders import PermanentSendError, SendError, get_whatsapp, send_email
from .templates import TEMPLATES, render_email, whatsapp_template

logger = logging.getLogger(__name__)

DELIVER_TASK = "communications.deliver"
MAX_ATTEMPTS = 5


class CommunicationError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class SendResult:
    status: str  # "QUEUED" ou "BLOCKED"
    communication_id: UUID | None = None
    reason: str = ""


def _blocked(
    organization_id: UUID,
    lead_id: UUID,
    channel: str,
    template: str,
    reason: str,
    actor: UUID | None,
) -> SendResult:
    audit(
        "communication.blocked",
        actor_id=actor,
        organization_id=organization_id,
        entity_type="lead",
        entity_id=lead_id,
        metadata={"channel": channel, "template": template, "reason": reason},
    )
    return SendResult(status="BLOCKED", reason=reason)


@transaction.atomic
def request(
    organization_id: UUID,
    lead_id: UUID,
    channel: str,
    template_code: str,
    context: dict[str, Any] | None = None,
    actor_id: UUID | None = None,
) -> SendResult:
    template = TEMPLATES.get(template_code)
    if template is None or channel not in Communication.Channel.values:
        raise CommunicationError("Modelo ou canal inválido.")
    contact = lead_contact(organization_id, lead_id)
    if contact is None:
        raise CommunicationError("Lead não encontrado.")
    grant = active_grant(lead_id, template.purpose, channel)
    if grant is None:
        return _blocked(
            organization_id,
            lead_id,
            channel,
            template_code,
            "Sem autorização do médico para este canal.",
            actor_id,
        )
    if channel == Communication.Channel.WHATSAPP and not contact.phone:
        return _blocked(
            organization_id,
            lead_id,
            channel,
            template_code,
            "Médico sem celular cadastrado.",
            actor_id,
        )
    comm = Communication.objects.create(
        organization_id=organization_id,
        lead_id=lead_id,
        channel=channel,
        purpose=template.purpose,
        template=template_code,
        consent_record_id=grant.id,
        requested_by=actor_id,
        payload=json.dumps(context or {}),
    )
    audit(
        "communication.queued",
        actor_id=actor_id,
        organization_id=organization_id,
        entity_type="communication",
        entity_id=comm.id,
        metadata={
            "channel": channel,
            "template": template_code,
            "consent_record_id": str(grant.id),
        },
    )
    enqueue_on_commit(DELIVER_TASK, str(comm.id))
    return SendResult(status="QUEUED", communication_id=comm.id)


def _context(comm: Communication) -> dict[str, Any]:
    contact = lead_contact(comm.organization_id, comm.lead_id)
    if contact is None:
        raise PermanentSendError("Lead não encontrado.")
    token = make_preferences_token(comm.organization_id, comm.lead_id)
    base = settings.SITE_BASE_URL.rstrip("/")
    return {
        "first_name": contact.first_name,
        "preferences_url": f"{base}/autorizacoes#{token}",
        "_email": contact.email,
        "_phone": contact.phone,
        **json.loads(comm.payload or "{}"),
    }


def _backoff(attempts: int) -> timedelta:
    ceiling = min(3600, 30 * 2 ** max(attempts - 1, 0))
    return timedelta(seconds=ceiling // 2 + secrets.randbelow(ceiling // 2 + 1))


def deliver(communication_id: UUID) -> Communication | None:
    with transaction.atomic():
        comm = (
            Communication.objects.select_for_update(skip_locked=True)
            .filter(
                pk=communication_id,
                status__in=[Communication.Status.QUEUED, Communication.Status.FAILED],
            )
            .first()
        )
        if comm is None or (
            comm.status == Communication.Status.FAILED and comm.next_attempt_at is None
        ):
            return None
        template = TEMPLATES[comm.template]
        if active_grant(comm.lead_id, comm.purpose, comm.channel) is None:
            comm.status = Communication.Status.CANCELLED
            comm.next_attempt_at = None
            comm.save(update_fields=["status", "next_attempt_at", "updated_at"])
            audit(
                "communication.cancelled",
                organization_id=comm.organization_id,
                entity_type="communication",
                entity_id=comm.id,
                metadata={"reason": "autorização revogada antes do envio"},
            )
            return comm
        comm.attempts += 1
        try:
            ctx = _context(comm)
            if comm.channel == Communication.Channel.EMAIL:
                subject, body = render_email(template, ctx)
                send_email(ctx["_email"], subject, body)
                provider_id = ""
            else:
                provider_id = get_whatsapp().send_template(
                    ctx["_phone"], whatsapp_template(template, ctx)
                )
        except SendError as exc:
            comm.last_error = str(exc)[:300]
            final = comm.attempts >= MAX_ATTEMPTS
            comm.status = Communication.Status.FAILED
            comm.next_attempt_at = None if final else timezone.now() + _backoff(comm.attempts)
            comm.save(
                update_fields=["status", "attempts", "last_error", "next_attempt_at", "updated_at"]
            )
            if final:
                notify(comm.organization_id, Notification.Kind.MESSAGE_FAILED, comm.lead_id)
            return comm
        except PermanentSendError as exc:
            comm.last_error = str(exc)[:300]
            comm.status = Communication.Status.FAILED
            comm.next_attempt_at = None
            comm.save(
                update_fields=["status", "attempts", "last_error", "next_attempt_at", "updated_at"]
            )
            notify(comm.organization_id, Notification.Kind.MESSAGE_FAILED, comm.lead_id)
            return comm
        comm.status = Communication.Status.SENT
        comm.provider_message_id = provider_id
        comm.sent_at = timezone.now()
        comm.next_attempt_at = None
        comm.last_error = ""
        comm.save(
            update_fields=[
                "status",
                "provider_message_id",
                "sent_at",
                "attempts",
                "next_attempt_at",
                "last_error",
                "updated_at",
            ]
        )
        audit(
            "communication.sent",
            organization_id=comm.organization_id,
            entity_type="communication",
            entity_id=comm.id,
            metadata={"channel": comm.channel, "template": comm.template},
        )
        return comm


def due_retries(limit: int = 50) -> list[UUID]:
    return list(
        Communication.objects.filter(
            status=Communication.Status.FAILED, next_attempt_at__lte=timezone.now()
        ).values_list("id", flat=True)[:limit]
    )


# --- status vindo do provedor ----------------------------------------------------

STATUS_ORDER = ["SENT", "DELIVERED", "READ"]


def update_status(provider_message_id: str, status: str) -> None:
    """Status do WhatsApp (sent/delivered/read/failed). Nunca regride."""
    new = status.upper()
    comm = Communication.objects.filter(provider_message_id=provider_message_id).first()
    if comm is None:
        return
    if new == "FAILED":
        comm.status = Communication.Status.FAILED
        comm.next_attempt_at = None
        comm.save(update_fields=["status", "next_attempt_at", "updated_at"])
        notify(comm.organization_id, Notification.Kind.MESSAGE_FAILED, comm.lead_id)
        return
    if new in STATUS_ORDER and (
        comm.status not in STATUS_ORDER or STATUS_ORDER.index(new) > STATUS_ORDER.index(comm.status)
    ):
        comm.status = new
        comm.save(update_fields=["status", "updated_at"])


# --- notificações internas ----------------------------------------------------------


def notify(
    organization_id: UUID, kind: str, lead_id: UUID | None = None, user_id: UUID | None = None
) -> Notification:
    return Notification.objects.create(
        organization_id=organization_id, kind=kind, lead_id=lead_id, user_id=user_id
    )
