"""API pública síncrona do módulo crm.

Outros módulos só podem importar deste arquivo e de `events.py`.
"""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from .models import Lead


def lead_exists(organization_id: UUID, lead_id: UUID) -> bool:
    return Lead.objects.filter(organization_id=organization_id, pk=lead_id).exists()


def can_view(organization_id: UUID, user_id: UUID, role: str, lead_id: UUID) -> bool:
    """O papel enxerga este lead? (advogado: só encaminhados com autorização)."""
    from .workflow import Viewer, visible_leads

    viewer = Viewer(organization_id=organization_id, user_id=user_id, role=role)
    return visible_leads(viewer).filter(pk=lead_id).exists()


@dataclass(frozen=True, slots=True)
class LeadSummary:
    id: UUID
    full_name: str
    uf: str
    stage: str
    income_sources: str


def lead_summary(organization_id: UUID, lead_id: UUID) -> LeadSummary | None:
    lead = Lead.objects.filter(organization_id=organization_id, pk=lead_id).first()
    if lead is None:
        return None
    return LeadSummary(
        id=lead.id,
        full_name=lead.full_name,
        uf=lead.uf,
        stage=lead.stage,
        income_sources=lead.income_sources,
    )


def set_stage_as_lawyer(
    organization_id: UUID, lawyer_id: UUID, lead_id: UUID, stage: str, note: str
) -> None:
    """Registra no funil a etapa decidida pelo escritório (mesmas regras do painel)."""
    from .workflow import Viewer, change_stage

    viewer = Viewer(organization_id=organization_id, user_id=lawyer_id, role="LAWYER")
    change_stage(viewer, lead_id, stage, note)


@dataclass(frozen=True, slots=True)
class LeadContact:
    """Contato para envio de mensagens. Só o módulo de comunicação deve usar."""

    first_name: str
    email: str
    phone: str


def lead_contact(organization_id: UUID, lead_id: UUID) -> LeadContact | None:
    lead = Lead.objects.filter(organization_id=organization_id, pk=lead_id).first()
    if lead is None:
        return None
    return LeadContact(first_name=lead.full_name.split()[0], email=lead.email, phone=lead.phone)


def leads_by_phone(phone: str) -> list[tuple[UUID, UUID]]:
    """(organização, lead) com este celular, pela impressão digital (sem descriptografar)."""
    from shared.utilities.fingerprint import fingerprint, normalize_phone

    fp = fingerprint("phone", normalize_phone(phone))
    return list(Lead.objects.filter(phone_fingerprint=fp).values_list("organization_id", "id"))


def lead_owner(organization_id: UUID, lead_id: UUID) -> UUID | None:
    return (
        Lead.objects.filter(organization_id=organization_id, pk=lead_id)
        .values_list("owner_id", flat=True)
        .first()
    )


def lead_metrics(organization_id: UUID, since: Any, until: Any) -> dict[str, Any]:
    """Agregados de leads criados no período (contagens, nunca dados pessoais)."""
    from . import metrics

    return {
        **metrics.lead_counts(organization_id, since, until),
        **metrics.funnel_and_times(organization_id, since, until),
        "stage_labels": metrics.stage_labels(),
    }


__all__ = [
    "LeadContact",
    "LeadSummary",
    "can_view",
    "lead_contact",
    "lead_exists",
    "lead_metrics",
    "lead_owner",
    "lead_summary",
    "leads_by_phone",
    "set_stage_as_lawyer",
]
