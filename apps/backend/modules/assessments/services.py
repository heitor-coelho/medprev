from dataclasses import dataclass
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from modules.audit.public import record as audit
from shared.domain.events import DomainEvent
from shared.exceptions import DomainError
from shared.infrastructure.outbox.service import publish_event

from . import events
from .models import Assessment, Period

ANSWER_FIELDS = (
    "multiple_jobs",
    "different_establishments",
    "individual_contributor",
    "period",
    "period_from_year",
    "period_to_year",
    "has_cnis_access",
    "wants_law_firm_review",
)


class AssessmentError(DomainError):
    pass


def _validate(data: dict[str, Any]) -> None:
    if data["period"] == Period.CUSTOM:
        start, end = data.get("period_from_year"), data.get("period_to_year")
        year = timezone.now().year
        if not start or not end:
            raise AssessmentError("Informe o ano inicial e o final do período.")
        if not (1970 <= start <= end <= year):
            raise AssessmentError("Período inválido: confira os anos.")
    else:
        data["period_from_year"] = None
        data["period_to_year"] = None


@transaction.atomic
def submit(
    organization_id: UUID, lead_id: UUID, filled_by: UUID, data: dict[str, Any]
) -> Assessment:
    """Grava uma nova versão das respostas (a anterior continua no histórico)."""
    answers = {f: data.get(f) for f in ANSWER_FIELDS}
    _validate(answers)
    last = Assessment.objects.filter(lead_id=lead_id).aggregate(v=Max("version"))["v"] or 0
    assessment = Assessment.objects.create(
        organization_id=organization_id,
        lead_id=lead_id,
        version=last + 1,
        filled_by=filled_by,
        **answers,
    )
    audit(
        "assessment.submitted",
        actor_id=filled_by,
        organization_id=organization_id,
        entity_type="lead",
        entity_id=lead_id,
        metadata={"version": assessment.version},
    )
    publish_event(
        DomainEvent(
            event_type=events.SUBMITTED,
            aggregate_type="lead",
            aggregate_id=str(lead_id),
            payload={
                "assessment_id": str(assessment.id),
                "version": assessment.version,
                "wants_law_firm_review": assessment.wants_law_firm_review,
            },
        )
    )
    return assessment


def latest(lead_id: UUID) -> Assessment | None:
    return Assessment.objects.filter(lead_id=lead_id).order_by("-version").first()


@dataclass(frozen=True, slots=True)
class AssessmentStatus:
    completed: bool
    wants_law_firm_review: bool
    version: int | None


def status(lead_id: UUID) -> AssessmentStatus:
    a = latest(lead_id)
    if a is None:
        return AssessmentStatus(completed=False, wants_law_firm_review=False, version=None)
    return AssessmentStatus(
        completed=True, wants_law_firm_review=a.wants_law_firm_review, version=a.version
    )
