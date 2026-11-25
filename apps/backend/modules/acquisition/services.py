"""Ciclo de vida da campanha: rascunho -> revisão -> aprovada/recusada -> arquivada."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from modules.audit.public import record as audit
from shared.domain.events import DomainEvent
from shared.exceptions import DomainError, PermissionDeniedError
from shared.infrastructure.outbox.service import publish_event

from . import events
from .models import REVIEWED_FIELDS, Campaign, CampaignSpend

Status = Campaign.Status
EDITABLE_FIELDS = REVIEWED_FIELDS


class CampaignError(DomainError):
    pass


def _audit(action: str, campaign: Campaign, actor_id: UUID, **metadata: Any) -> None:
    audit(
        action,
        actor_id=actor_id,
        organization_id=campaign.organization_id,
        entity_type="campaign",
        entity_id=campaign.id,
        metadata={"status": campaign.status, **metadata},
    )


def _publish(event_type: str, campaign: Campaign) -> None:
    publish_event(
        DomainEvent(
            event_type=event_type,
            aggregate_type="campaign",
            aggregate_id=str(campaign.id),
            payload={"status": campaign.status, "utm_campaign": campaign.utm_campaign},
        )
    )


def _locked(campaign_id: UUID, organization_id: UUID) -> Campaign:
    campaign = (
        Campaign.objects.select_for_update()
        .filter(pk=campaign_id, organization_id=organization_id)
        .first()
    )
    if campaign is None:
        raise CampaignError("Campanha não encontrada.")
    return campaign


@transaction.atomic
def create(organization_id: UUID, actor_id: UUID, data: dict[str, Any]) -> Campaign:
    if Campaign.objects.filter(
        organization_id=organization_id, utm_campaign=data["utm_campaign"]
    ).exists():
        raise CampaignError("Já existe uma campanha com este utm_campaign.")
    campaign = Campaign.objects.create(
        organization_id=organization_id,
        created_by=actor_id,
        **{f: data[f] for f in EDITABLE_FIELDS if f in data},
    )
    _audit("campaign.created", campaign, actor_id)
    return campaign


@transaction.atomic
def update(
    campaign_id: UUID, organization_id: UUID, actor_id: UUID, data: dict[str, Any]
) -> Campaign:
    campaign = _locked(campaign_id, organization_id)
    if campaign.status in (Status.ARCHIVED, Status.PENDING_REVIEW):
        raise CampaignError("Campanha arquivada ou em revisão não pode ser editada.")
    changed = [f for f in EDITABLE_FIELDS if f in data and data[f] != getattr(campaign, f)]
    if not changed:
        return campaign
    for f in changed:
        setattr(campaign, f, data[f])
    invalidated = campaign.status == Status.APPROVED
    if campaign.status in (Status.APPROVED, Status.REJECTED):
        campaign.status = Status.DRAFT
        campaign.approved_content_sha256 = ""
    campaign.save()
    _audit("campaign.updated", campaign, actor_id, fields=changed)
    if invalidated:
        _audit("campaign.approval_invalidated", campaign, actor_id, fields=changed)
        _publish(events.APPROVAL_INVALIDATED, campaign)
    return campaign


@transaction.atomic
def submit(campaign_id: UUID, organization_id: UUID, actor_id: UUID) -> Campaign:
    campaign = _locked(campaign_id, organization_id)
    if campaign.status not in (Status.DRAFT, Status.REJECTED):
        raise CampaignError("Só rascunhos ou campanhas recusadas vão para revisão.")
    campaign.status = Status.PENDING_REVIEW
    campaign.submitted_at = timezone.now()
    campaign.save(update_fields=["status", "submitted_at", "updated_at"])
    _audit("campaign.submitted", campaign, actor_id)
    _publish(events.SUBMITTED, campaign)
    return campaign


@transaction.atomic
def review(
    campaign_id: UUID, organization_id: UUID, lawyer_id: UUID, approve: bool, notes: str
) -> Campaign:
    campaign = _locked(campaign_id, organization_id)
    if campaign.status != Status.PENDING_REVIEW:
        raise CampaignError("A campanha não está aguardando revisão.")
    if campaign.created_by == lawyer_id:
        raise PermissionDeniedError("Quem criou a campanha não pode revisá-la.")
    if not approve and not notes.strip():
        raise CampaignError("Explique o motivo da recusa.")
    campaign.status = Status.APPROVED if approve else Status.REJECTED
    campaign.reviewed_by = lawyer_id
    campaign.reviewed_at = timezone.now()
    campaign.review_notes = notes.strip()
    campaign.approved_content_sha256 = campaign.content_sha256() if approve else ""
    campaign.save()
    _audit(
        "campaign.approved" if approve else "campaign.rejected",
        campaign,
        lawyer_id,
        content_sha256=campaign.approved_content_sha256,
    )
    _publish(events.APPROVED if approve else events.REJECTED, campaign)
    return campaign


@transaction.atomic
def archive(campaign_id: UUID, organization_id: UUID, actor_id: UUID) -> Campaign:
    campaign = _locked(campaign_id, organization_id)
    if campaign.status == Status.ARCHIVED:
        return campaign
    campaign.status = Status.ARCHIVED
    campaign.save(update_fields=["status", "updated_at"])
    _audit("campaign.archived", campaign, actor_id)
    _publish(events.ARCHIVED, campaign)
    return campaign


@dataclass(frozen=True, slots=True)
class ApprovedCampaign:
    id: UUID
    name: str
    channel: str
    utm_campaign: str


def approved_campaign(organization_id: UUID, utm_campaign: str) -> ApprovedCampaign | None:
    """Campanha publicável para atribuição de origem. Conteúdo alterado após a
    aprovação não conta, mesmo que o status tenha sido mexido por fora do serviço."""
    c = Campaign.objects.filter(
        organization_id=organization_id, utm_campaign=utm_campaign, status=Status.APPROVED
    ).first()
    if c is None or c.approved_content_sha256 != c.content_sha256():
        return None
    return ApprovedCampaign(id=c.id, name=c.name, channel=c.channel, utm_campaign=c.utm_campaign)


@transaction.atomic
def set_spend(
    campaign_id: UUID, organization_id: UUID, actor_id: UUID, month: Any, amount: Any
) -> CampaignSpend:
    campaign = Campaign.objects.filter(pk=campaign_id, organization_id=organization_id).first()
    if campaign is None:
        raise CampaignError("Campanha não encontrada.")
    if amount < 0:
        raise CampaignError("O investimento não pode ser negativo.")
    spend, _ = CampaignSpend.objects.update_or_create(
        campaign=campaign,
        month=month.replace(day=1),
        defaults={"amount": amount, "created_by": actor_id},
    )
    _audit("campaign.spend_set", campaign, actor_id, month=str(spend.month), amount=str(amount))
    return spend


def spend_by_campaign(organization_id: UUID, since: Any, until: Any) -> dict[str, Any]:
    """Investimento por campanha nos meses que tocam o período."""
    rows = CampaignSpend.objects.filter(
        campaign__organization_id=organization_id,
        month__gte=since.replace(day=1),
        month__lte=until,
    ).values_list("campaign_id", "amount")
    totals: dict[str, Any] = {}
    for cid, amount in rows:
        totals[str(cid)] = totals.get(str(cid), 0) + amount
    return totals


def campaign_names(organization_id: UUID) -> dict[str, tuple[str, str]]:
    return {
        str(cid): (name, utm)
        for cid, name, utm in Campaign.objects.filter(organization_id=organization_id).values_list(
            "id", "name", "utm_campaign"
        )
    }
