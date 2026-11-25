"""Atos do escritório sobre um caso. Cada um registra a decisão e atualiza o funil."""

from uuid import UUID

from django.db import transaction

from modules.audit.public import record as audit
from modules.crm.public import lead_summary, set_stage_as_lawyer
from shared.domain.events import DomainEvent
from shared.exceptions import DomainError
from shared.infrastructure.outbox.service import publish_event

from . import events
from .models import LegalCase, LegalDecision

Status = LegalCase.Status
Kind = LegalDecision.Kind


class CaseError(DomainError):
    pass


class CaseNotFoundError(CaseError):
    pass


@transaction.atomic
def open_case(organization_id: UUID, lead_id: UUID) -> LegalCase:
    """Abre (ou reabre) o caso quando o lead é encaminhado. Idempotente."""
    case, created = LegalCase.objects.select_for_update().get_or_create(
        lead_id=lead_id, defaults={"organization_id": organization_id}
    )
    if not created and case.status != Status.CONCLUDED:
        return case
    if not created:
        case.status = Status.OPEN
        case.outcome = ""
        case.save(update_fields=["status", "outcome", "updated_at"])
    LegalDecision.objects.create(case=case, kind=Kind.OPENED)
    publish_event(
        DomainEvent(
            event_type=events.CASE_OPENED,
            aggregate_type="legal_case",
            aggregate_id=str(case.id),
            payload={"lead_id": str(lead_id)},
        )
    )
    return case


def _locked(organization_id: UUID, case_id: UUID) -> LegalCase:
    case = (
        LegalCase.objects.select_for_update()
        .filter(pk=case_id, organization_id=organization_id)
        .first()
    )
    if case is None:
        raise CaseNotFoundError("Caso não encontrado.")
    return case


def _record(case: LegalCase, kind: str, lawyer_id: UUID, **fields: object) -> LegalDecision:
    decision = LegalDecision.objects.create(case=case, kind=kind, lawyer_id=lawyer_id, **fields)
    audit(
        f"legal_case.{kind.lower()}",
        actor_id=lawyer_id,
        organization_id=case.organization_id,
        entity_type="legal_case",
        entity_id=case.id,
        metadata={"lead_id": str(case.lead_id), "outcome": str(fields.get("outcome", ""))},
    )
    return decision


def _ensure_in_review(case: LegalCase, lawyer_id: UUID) -> None:
    summary = lead_summary(case.organization_id, case.lead_id)
    if summary and summary.stage == "FORWARDED":
        set_stage_as_lawyer(
            case.organization_id, lawyer_id, case.lead_id, "IN_LEGAL_REVIEW", "Análise iniciada."
        )


@transaction.atomic
def start_review(organization_id: UUID, case_id: UUID, lawyer_id: UUID) -> LegalCase:
    case = _locked(organization_id, case_id)
    if case.status == Status.CONCLUDED:
        raise CaseError("O caso já foi concluído.")
    _ensure_in_review(case, lawyer_id)
    case.status = Status.IN_REVIEW
    case.lawyer_id = case.lawyer_id or lawyer_id
    case.save(update_fields=["status", "lawyer_id", "updated_at"])
    _record(case, Kind.REVIEW_STARTED, lawyer_id)
    return case


@transaction.atomic
def request_documents(
    organization_id: UUID, case_id: UUID, lawyer_id: UUID, documents: list[str], message: str
) -> LegalCase:
    items = [d.strip()[:200] for d in documents if d.strip()]
    if not items:
        raise CaseError("Liste ao menos um documento.")
    case = _locked(organization_id, case_id)
    if case.status == Status.CONCLUDED:
        raise CaseError("O caso já foi concluído.")
    _ensure_in_review(case, lawyer_id)
    case.status = Status.AWAITING_DOCUMENTS
    case.save(update_fields=["status", "updated_at"])
    _record(case, Kind.DOCUMENTS_REQUESTED, lawyer_id, documents=items, reasoning=message.strip())
    publish_event(
        DomainEvent(
            event_type=events.DOCUMENTS_REQUESTED,
            aggregate_type="legal_case",
            aggregate_id=str(case.id),
            payload={"lead_id": str(case.lead_id), "count": len(items)},
        )
    )
    return case


@transaction.atomic
def conclude(
    organization_id: UUID, case_id: UUID, lawyer_id: UUID, outcome: str, reasoning: str
) -> LegalCase:
    """Conclusão é decisão do advogado e exige justificativa."""
    if outcome not in LegalCase.Outcome.values:
        raise CaseError("Conclusão inválida.")
    if len(reasoning.strip()) < 20:
        raise CaseError("Escreva a justificativa da conclusão (mínimo de 20 caracteres).")
    case = _locked(organization_id, case_id)
    if case.status == Status.CONCLUDED:
        raise CaseError("O caso já foi concluído.")
    _ensure_in_review(case, lawyer_id)
    stage = "REVIEW_DONE" if outcome == LegalCase.Outcome.VIABLE else "NOT_VIABLE"
    set_stage_as_lawyer(
        organization_id, lawyer_id, case.lead_id, stage, "Conclusão registrada pelo escritório."
    )
    case.status = Status.CONCLUDED
    case.outcome = outcome
    case.save(update_fields=["status", "outcome", "updated_at"])
    _record(case, Kind.CONCLUDED, lawyer_id, outcome=outcome, reasoning=reasoning.strip())
    publish_event(
        DomainEvent(
            event_type=events.CONCLUDED,
            aggregate_type="legal_case",
            aggregate_id=str(case.id),
            payload={
                "lead_id": str(case.lead_id),
                "outcome": outcome,
                "organization_id": str(organization_id),
            },
        )
    )
    return case


@transaction.atomic
def document_received(lead_id: UUID, kind: str) -> None:
    """Documento verificado chegou: caso que aguardava documentos volta para análise."""
    case = LegalCase.objects.select_for_update().filter(lead_id=lead_id).first()
    if case is None or case.status == Status.CONCLUDED:
        return
    LegalDecision.objects.create(case=case, kind=Kind.DOCUMENTS_RECEIVED, documents=[kind])
    if case.status == Status.AWAITING_DOCUMENTS:
        case.status = Status.IN_REVIEW
        case.save(update_fields=["status", "updated_at"])


@transaction.atomic
def mark_hired(organization_id: UUID, case_id: UUID, lawyer_id: UUID) -> LegalCase:
    case = _locked(organization_id, case_id)
    if case.outcome != LegalCase.Outcome.VIABLE:
        raise CaseError("Só um caso concluído com fundamento pode ter contratação registrada.")
    if case.hired:
        return case
    set_stage_as_lawyer(
        organization_id,
        lawyer_id,
        case.lead_id,
        "HIRED",
        "Contratação formalizada com o escritório.",
    )
    case.hired = True
    case.save(update_fields=["hired", "updated_at"])
    _record(case, Kind.HIRED, lawyer_id)
    return case
