"""API pública síncrona do módulo crm.

Outros módulos só podem importar deste arquivo e de `events.py`.
"""

from dataclasses import dataclass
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


__all__ = ["LeadSummary", "can_view", "lead_exists", "lead_summary", "set_stage_as_lawyer"]
