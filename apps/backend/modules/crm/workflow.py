"""Atendimento no painel: quem vê o quê, mudança de etapa, responsável e notas."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Count, QuerySet

from modules.accounts.public import is_active_member
from modules.assessments.public import status as assessment_status
from modules.audit.public import record as audit
from modules.consent.public import Channel, Purpose, active_grant, subjects_with_active_grant
from shared.domain.events import DomainEvent
from shared.exceptions import DomainError, PermissionDeniedError
from shared.infrastructure.outbox.service import publish_event
from shared.utilities.fingerprint import fingerprint, normalize_email

from . import events, pipeline
from .models import Lead, LeadActivity

STAFF = ("ADMIN", "OPERATOR")
BOARD_LIMIT = 50


class LeadError(DomainError):
    pass


class LeadNotFoundError(LeadError):
    pass


@dataclass(frozen=True, slots=True)
class Viewer:
    organization_id: UUID
    user_id: UUID
    role: str


# --- visibilidade ------------------------------------------------------------


def visible_leads(viewer: Viewer) -> QuerySet[Lead]:
    """Leads que o papel pode ver. Advogado: só encaminhados, com autorização em vigor."""
    qs = Lead.objects.filter(organization_id=viewer.organization_id).select_related("attribution")
    if viewer.role in STAFF:
        return qs
    if viewer.role == "LAWYER":
        qs = qs.filter(stage__in=pipeline.VISIBLE_TO_LAWYER)
        allowed = subjects_with_active_grant(
            list(qs.values_list("id", flat=True)), Purpose.LAW_FIRM_SHARING, Channel.NONE
        )
        return qs.filter(id__in=allowed)
    return qs.none()


def apply_filters(qs: QuerySet[Lead], viewer: Viewer, params: dict[str, str]) -> QuerySet[Lead]:
    if stage := params.get("stage"):
        qs = qs.filter(stage=stage)
    if uf := params.get("uf"):
        qs = qs.filter(uf=uf.upper()[:2])
    if source := params.get("utm_source"):
        qs = qs.filter(attribution__utm_source=source)
    owner = params.get("owner")
    if owner == "me":
        qs = qs.filter(owner_id=viewer.user_id)
    elif owner == "none":
        qs = qs.filter(owner_id__isnull=True)
    if q := (params.get("q") or "").strip():
        if "@" in q:  # e-mail: busca exata pela impressão digital, sem descriptografar tudo
            qs = qs.filter(email_fingerprint=fingerprint("email", normalize_email(q)))
        else:
            qs = qs.filter(full_name__icontains=q[:100])
    return qs


def board(viewer: Viewer, params: dict[str, str]) -> list[dict[str, Any]]:
    """Kanban: cada etapa com o total e os leads mais recentes."""
    qs = apply_filters(visible_leads(viewer), viewer, params)
    counts = dict(qs.values_list("stage").annotate(n=Count("id")).values_list("stage", "n"))
    columns = []
    for stage in pipeline.ORDER:
        if viewer.role == "LAWYER" and stage not in pipeline.VISIBLE_TO_LAWYER:
            continue
        leads = list(qs.filter(stage=stage).order_by("-last_submitted_at")[:BOARD_LIMIT])
        columns.append({"stage": stage, "count": counts.get(stage, 0), "leads": leads})
    return columns


def get_visible(viewer: Viewer, lead_id: UUID) -> Lead:
    lead = visible_leads(viewer).filter(pk=lead_id).first()
    if lead is None:
        raise LeadNotFoundError("Lead não encontrado.")
    return lead


def open_lead(viewer: Viewer, lead_id: UUID) -> Lead:
    """Abre a ficha (dados pessoais): o acesso fica na auditoria."""
    lead = get_visible(viewer, lead_id)
    audit(
        "lead.viewed",
        actor_id=viewer.user_id,
        organization_id=viewer.organization_id,
        entity_type="lead",
        entity_id=lead.id,
        metadata={"role": viewer.role},
    )
    return lead


# --- mudanças ---------------------------------------------------------------------


def _locked(viewer: Viewer, lead_id: UUID) -> Lead:
    get_visible(viewer, lead_id)
    return Lead.objects.select_for_update().get(pk=lead_id)


def _activity(
    lead: Lead, kind: str, actor: UUID | None, data: dict[str, Any], note: str = ""
) -> None:
    LeadActivity.objects.create(lead=lead, kind=kind, actor_id=actor, data=data, note=note)


@transaction.atomic
def change_stage(viewer: Viewer, lead_id: UUID, target: str, note: str = "") -> Lead:
    lead = _locked(viewer, lead_id)
    try:
        pipeline.check(lead.stage, target, viewer.role)
    except pipeline.TransitionError as exc:
        raise LeadError(str(exc)) from exc
    if (
        target == Lead.Stage.FORWARDED
        and active_grant(lead.id, Purpose.LAW_FIRM_SHARING, Channel.NONE) is None
    ):
        raise LeadError("O médico não autorizou o encaminhamento ao escritório.")
    if target in (Lead.Stage.PREQUALIFIED, Lead.Stage.FORWARDED):
        questionnaire = assessment_status(lead.id)
        if not questionnaire.completed:
            raise LeadError("Preencha o questionário preliminar antes desta etapa.")
        if target == Lead.Stage.FORWARDED and not questionnaire.wants_law_firm_review:
            raise LeadError("O médico não pediu a avaliação do escritório no questionário.")
    if target in (Lead.Stage.NOT_VIABLE, Lead.Stage.CLOSED) and not note.strip():
        raise LeadError("Registre o motivo em uma nota.")

    previous = lead.stage
    lead.stage = target
    lead.save(update_fields=["stage", "updated_at"])
    _activity(
        lead,
        LeadActivity.Kind.STAGE_CHANGED,
        viewer.user_id,
        {"from": previous, "to": target},
        note,
    )
    audit(
        "lead.stage_changed",
        actor_id=viewer.user_id,
        organization_id=viewer.organization_id,
        entity_type="lead",
        entity_id=lead.id,
        metadata={"from": previous, "to": target},
    )
    publish_event(
        DomainEvent(
            event_type=events.STAGE_CHANGED,
            aggregate_type="lead",
            aggregate_id=str(lead.id),
            payload={
                "from": previous,
                "to": target,
                "organization_id": str(viewer.organization_id),
            },
        )
    )
    return lead


@transaction.atomic
def document_received(organization_id: UUID, lead_id: UUID, kind: str) -> None:
    """Ato do sistema: documento verificado chegou. Aguardando -> Documentação recebida."""
    lead = (
        Lead.objects.select_for_update().filter(pk=lead_id, organization_id=organization_id).first()
    )
    if lead is None:
        return
    data: dict[str, Any] = {"kind": kind}
    if lead.stage == Lead.Stage.AWAITING_DOCUMENTS:
        lead.stage = Lead.Stage.DOCUMENTS_RECEIVED
        lead.save(update_fields=["stage", "updated_at"])
        data["stage"] = {"from": Lead.Stage.AWAITING_DOCUMENTS, "to": Lead.Stage.DOCUMENTS_RECEIVED}
        publish_event(
            DomainEvent(
                event_type=events.STAGE_CHANGED,
                aggregate_type="lead",
                aggregate_id=str(lead.id),
                payload={
                    "from": Lead.Stage.AWAITING_DOCUMENTS,
                    "to": Lead.Stage.DOCUMENTS_RECEIVED,
                    "organization_id": str(organization_id),
                },
            )
        )
    _activity(lead, LeadActivity.Kind.DOCUMENT_RECEIVED, None, data)


@transaction.atomic
def assign(viewer: Viewer, lead_id: UUID, owner_id: UUID | None) -> Lead:
    if viewer.role not in STAFF:
        raise PermissionDeniedError("Só a equipe de atendimento define responsáveis.")
    lead = _locked(viewer, lead_id)
    if owner_id is not None and not is_active_member(viewer.organization_id, owner_id, STAFF):
        raise LeadError("O responsável precisa ser da equipe de atendimento desta organização.")
    if lead.owner_id == owner_id:
        return lead
    previous = lead.owner_id
    lead.owner_id = owner_id
    lead.save(update_fields=["owner_id", "updated_at"])
    _activity(
        lead,
        LeadActivity.Kind.OWNER_CHANGED,
        viewer.user_id,
        {"from": str(previous) if previous else None, "to": str(owner_id) if owner_id else None},
    )
    audit(
        "lead.owner_changed",
        actor_id=viewer.user_id,
        organization_id=viewer.organization_id,
        entity_type="lead",
        entity_id=lead.id,
    )
    return lead


@transaction.atomic
def add_note(viewer: Viewer, lead_id: UUID, body: str) -> LeadActivity:
    lead = get_visible(viewer, lead_id)
    body = body.strip()
    if not body:
        raise LeadError("A nota está vazia.")
    activity = LeadActivity.objects.create(
        lead=lead, kind=LeadActivity.Kind.NOTE, actor_id=viewer.user_id, note=body[:5000]
    )
    audit(
        "lead.note_added",
        actor_id=viewer.user_id,
        organization_id=viewer.organization_id,
        entity_type="lead",
        entity_id=lead.id,
    )
    return activity
