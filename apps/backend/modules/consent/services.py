"""Casos de uso de consentimento."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from modules.audit.public import record as audit
from shared.domain.events import DomainEvent
from shared.exceptions import DomainError
from shared.infrastructure.outbox.service import publish_event
from shared.utilities.correlation import get_correlation_id

from . import events
from .models import Channel, ConsentRecord, ConsentText, Purpose, Source

PREFERENCES_SALT = "consent.preferences"
PREFERENCES_MAX_AGE = 60 * 60 * 24 * 180  # 180 dias


class ConsentError(DomainError):
    pass


def _validate_pair(purpose: str, channel: str) -> None:
    if purpose not in Purpose.values or channel not in Channel.values:
        raise ConsentError("Finalidade ou canal inválido.")
    needs_channel = purpose != Purpose.LAW_FIRM_SHARING
    if needs_channel == (channel == Channel.NONE):
        raise ConsentError(
            "Encaminhamento ao escritório não tem canal; as demais finalidades exigem um."
        )


# --- textos ------------------------------------------------------------------


@transaction.atomic
def create_text(
    organization_id: UUID, purpose: str, channel: str, body: str, actor_id: UUID
) -> ConsentText:
    _validate_pair(purpose, channel)
    body = body.strip()
    if len(body) < 20:
        raise ConsentError("O texto da autorização está curto demais.")
    last = ConsentText.objects.filter(
        organization_id=organization_id, purpose=purpose, channel=channel
    ).aggregate(v=Max("version"))["v"]
    text = ConsentText.objects.create(
        organization_id=organization_id,
        purpose=purpose,
        channel=channel,
        version=(last or 0) + 1,
        body=body,
        created_by=actor_id,
    )
    audit(
        "consent.text_created",
        actor_id=actor_id,
        organization_id=organization_id,
        entity_type="consent_text",
        entity_id=text.id,
        metadata={"purpose": purpose, "channel": channel, "version": text.version},
    )
    return text


@transaction.atomic
def approve_text(text_id: UUID, organization_id: UUID, lawyer_id: UUID) -> ConsentText:
    text = (
        ConsentText.objects.select_for_update()
        .filter(pk=text_id, organization_id=organization_id)
        .first()
    )
    if text is None:
        raise ConsentError("Texto não encontrado.")
    if text.status != ConsentText.Status.DRAFT:
        raise ConsentError("Só um rascunho pode ser aprovado.")
    now = timezone.now()
    ConsentText.objects.filter(
        organization_id=organization_id,
        purpose=text.purpose,
        channel=text.channel,
        status=ConsentText.Status.APPROVED,
    ).update(status=ConsentText.Status.RETIRED, retired_at=now)
    text.status = ConsentText.Status.APPROVED
    text.approved_by = lawyer_id
    text.approved_at = now
    text.save(update_fields=["status", "approved_by", "approved_at", "body_sha256"])
    audit(
        "consent.text_approved",
        actor_id=lawyer_id,
        organization_id=organization_id,
        entity_type="consent_text",
        entity_id=text.id,
        metadata={"purpose": text.purpose, "channel": text.channel, "version": text.version},
    )
    publish_event(
        DomainEvent(
            event_type=events.TEXT_APPROVED,
            aggregate_type="consent_text",
            aggregate_id=str(text.id),
            payload={"purpose": text.purpose, "channel": text.channel, "version": text.version},
        )
    )
    return text


def preview_drafts() -> bool:
    """Prévia de rascunhos: só em desenvolvimento (DEBUG), nunca em produção."""
    return bool(settings.DEBUG and getattr(settings, "CONSENT_PREVIEW_DRAFTS", False))


def current_text(organization_id: UUID, purpose: str, channel: str) -> ConsentText | None:
    qs = ConsentText.objects.filter(
        organization_id=organization_id, purpose=purpose, channel=channel
    )
    text = qs.filter(status=ConsentText.Status.APPROVED).first()
    if text is None and preview_drafts():
        text = qs.filter(status=ConsentText.Status.DRAFT).order_by("-version").first()
    return text


# --- concessão e revogação ----------------------------------------------------


def latest_record(subject_id: UUID, purpose: str, channel: str) -> ConsentRecord | None:
    return (
        ConsentRecord.objects.filter(subject_id=subject_id, purpose=purpose, channel=channel)
        .order_by("-occurred_at", "-id")
        .first()
    )


def _locked_latest(subject_id: UUID, purpose: str, channel: str) -> ConsentRecord | None:
    """Último registro, travado: concessões e revogações simultâneas do mesmo par entram em fila."""
    return (
        ConsentRecord.objects.select_for_update()
        .filter(subject_id=subject_id, purpose=purpose, channel=channel)
        .order_by("-occurred_at", "-id")
        .first()
    )


def _next_time(last: ConsentRecord | None) -> datetime:
    """Horário do novo registro, sempre depois do último do mesmo par.

    O estado atual é o registro mais recente; se o relógio da máquina voltar
    (ajuste de NTP, máquina virtual), uma revogação não pode ficar "antes" da
    concessão que ela revoga.
    """
    now = timezone.now()
    if last is not None and now <= last.occurred_at:
        return last.occurred_at + timedelta(microseconds=1)
    return now


def _evidence(text: ConsentText, evidence: dict[str, Any] | None) -> dict[str, Any]:
    data = dict(evidence or {})
    data["text_sha256"] = text.body_sha256
    data["text_version"] = text.version
    data["correlation_id"] = get_correlation_id() or ""
    return data


@transaction.atomic
def grant(
    *,
    organization_id: UUID,
    subject_id: UUID,
    purpose: str,
    channel: str,
    source: str,
    evidence: dict[str, Any] | None = None,
    actor_id: UUID | None = None,
) -> ConsentRecord:
    """Registra a concessão com o texto aprovado em vigor.

    Repetir a mesma concessão (mesmo texto) não cria registro novo.
    """
    _validate_pair(purpose, channel)
    if source not in Source.values:
        raise ConsentError("Origem inválida.")
    text = current_text(organization_id, purpose, channel)
    if text is None:
        raise ConsentError("Não há texto aprovado por advogado para esta autorização.")
    last = _locked_latest(subject_id, purpose, channel)
    if last and last.action == ConsentRecord.Action.GRANTED and last.text_id == text.id:
        return last
    rec = ConsentRecord.objects.create(
        organization_id=organization_id,
        subject_id=subject_id,
        purpose=purpose,
        channel=channel,
        action=ConsentRecord.Action.GRANTED,
        text=text,
        source=source,
        evidence=_evidence(text, evidence),
        actor_id=actor_id,
        occurred_at=_next_time(last),
    )
    _after(rec, "consent.granted", events.GRANTED)
    return rec


@transaction.atomic
def revoke(
    *,
    organization_id: UUID,
    subject_id: UUID,
    purpose: str,
    channel: str,
    source: str,
    reason: str = "",
    actor_id: UUID | None = None,
    evidence: dict[str, Any] | None = None,
) -> ConsentRecord:
    _validate_pair(purpose, channel)
    last = _locked_latest(subject_id, purpose, channel)
    if last is None or last.organization_id != organization_id:
        raise ConsentError("Não há autorização registrada para revogar.")
    if last.action == ConsentRecord.Action.REVOKED:
        return last
    data = dict(evidence or {})
    if reason:
        data["reason"] = reason[:500]
    rec = ConsentRecord.objects.create(
        organization_id=organization_id,
        subject_id=subject_id,
        purpose=purpose,
        channel=channel,
        action=ConsentRecord.Action.REVOKED,
        text=last.text,
        source=source,
        evidence=_evidence(last.text, data),
        actor_id=actor_id,
        occurred_at=_next_time(last),
    )
    _after(rec, "consent.revoked", events.REVOKED)
    return rec


def _after(rec: ConsentRecord, action: str, event_type: str) -> None:
    audit(
        action,
        actor_id=rec.actor_id,
        organization_id=rec.organization_id,
        entity_type="consent_record",
        entity_id=rec.id,
        metadata={"purpose": rec.purpose, "channel": rec.channel, "source": rec.source},
    )
    publish_event(
        DomainEvent(
            event_type=event_type,
            aggregate_type="consent_subject",
            aggregate_id=str(rec.subject_id),
            payload={
                "record_id": str(rec.id),
                "purpose": rec.purpose,
                "channel": rec.channel,
                "source": rec.source,
            },
        )
    )


# --- consulta -------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ConsentState:
    purpose: str
    channel: str
    granted: bool
    record_id: UUID
    text_version: int
    since: datetime


def current_state(subject_id: UUID) -> list[ConsentState]:
    """Estado atual de cada (finalidade, canal) que o titular já decidiu."""
    states: dict[tuple[str, str], ConsentState] = {}
    for rec in (
        ConsentRecord.objects.filter(subject_id=subject_id)
        .select_related("text")
        .order_by("occurred_at", "id")
    ):
        states[(rec.purpose, rec.channel)] = ConsentState(
            purpose=rec.purpose,
            channel=rec.channel,
            granted=rec.action == ConsentRecord.Action.GRANTED,
            record_id=rec.id,
            text_version=rec.text.version,
            since=rec.occurred_at,
        )
    return list(states.values())


def active_grant(subject_id: UUID, purpose: str, channel: str) -> ConsentRecord | None:
    """O registro de concessão em vigor, ou None. É o que autoriza uma comunicação."""
    last = latest_record(subject_id, purpose, channel)
    if last is None or last.action != ConsentRecord.Action.GRANTED:
        return None
    return last


def subjects_with_active_grant(subject_ids: list[UUID], purpose: str, channel: str) -> set[UUID]:
    """Quais titulares da lista têm a autorização em vigor (consulta em lote)."""
    latest: dict[UUID, str] = {}
    for subject_id, action in (
        ConsentRecord.objects.filter(subject_id__in=subject_ids, purpose=purpose, channel=channel)
        .order_by("occurred_at", "id")
        .values_list("subject_id", "action")
    ):
        latest[subject_id] = action
    return {s for s, a in latest.items() if a == ConsentRecord.Action.GRANTED}


# --- link de autorizações do titular -------------------------------------------


def make_preferences_token(organization_id: UUID, subject_id: UUID) -> str:
    return signing.dumps(
        {"o": str(organization_id), "s": str(subject_id)}, salt=PREFERENCES_SALT, compress=True
    )


def read_preferences_token(token: str) -> tuple[UUID, UUID]:
    try:
        data = signing.loads(token, salt=PREFERENCES_SALT, max_age=PREFERENCES_MAX_AGE)
        return UUID(data["o"]), UUID(data["s"])
    except (signing.BadSignature, KeyError, ValueError, TypeError) as exc:
        raise ConsentError("Link inválido ou expirado.") from exc
