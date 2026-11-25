"""Modo automático (seção 0 do HANDOFF): encaminha, avisa o escritório e registra o retorno.

Ninguém opera o funil. O sistema move o lead para "Encaminhado ao escritório"
quando o médico autorizou o envio dos dados, manda o e-mail ao escritório e
aceita um clique de retorno ("Contratou" / "Não seguiu"). Sem autorização,
nada sai para o escritório.
"""

import logging
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from typing import Any
from uuid import UUID

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from modules.accounts.public import member_emails
from modules.acquisition.public import campaign_names
from modules.audit.public import record as audit
from modules.consent.public import Channel, Purpose, active_grant
from modules.organizations.public import law_firm_contact
from shared.domain.events import DomainEvent
from shared.exceptions import DomainError
from shared.infrastructure.outbox.service import publish_event

from . import events
from .models import Lead, LeadActivity
from .services import whatsapp_greeting

logger = logging.getLogger(__name__)

OUTCOME_SALT = "crm.lead_outcome"
OUTCOME_MAX_AGE = 180 * 24 * 60 * 60
OUTCOMES = {"hired": Lead.Stage.HIRED, "not_followed": Lead.Stage.CLOSED}
OUTCOME_FROM = frozenset({Lead.Stage.FORWARDED, Lead.Stage.HIRED, Lead.Stage.CLOSED})


class Forward(StrEnum):
    MOVED = "moved"  # movido agora
    ALREADY = "already"  # já estava encaminhado (reentrega do evento)
    SKIPPED = "skipped"  # sem autorização ou fora da etapa inicial


class OutcomeError(DomainError):
    pass


def _stage_event(lead: Lead, previous: str, target: str) -> None:
    publish_event(
        DomainEvent(
            event_type=events.STAGE_CHANGED,
            aggregate_type="lead",
            aggregate_id=str(lead.id),
            payload={"from": previous, "to": target, "organization_id": str(lead.organization_id)},
        )
    )


# --- encaminhamento -------------------------------------------------------------------


@transaction.atomic
def forward(organization_id: UUID, lead_id: UUID) -> Forward:
    """Ato do sistema: Novo interessado -> Encaminhado, só com a autorização em vigor."""
    lead = (
        Lead.objects.select_for_update().filter(pk=lead_id, organization_id=organization_id).first()
    )
    if lead is None:
        return Forward.SKIPPED
    if lead.stage == Lead.Stage.FORWARDED:
        return Forward.ALREADY
    if lead.stage != Lead.Stage.NEW:
        return Forward.SKIPPED
    if active_grant(lead.id, Purpose.LAW_FIRM_SHARING, Channel.NONE) is None:
        return Forward.SKIPPED
    previous, lead.stage = lead.stage, Lead.Stage.FORWARDED
    lead.save(update_fields=["stage", "updated_at"])
    change = {"from": previous, "to": lead.stage}
    LeadActivity.objects.create(
        lead=lead, kind=LeadActivity.Kind.STAGE_CHANGED, data={**change, "by": "system"}
    )
    audit(
        "lead.auto_forwarded",
        organization_id=organization_id,
        entity_type="lead",
        entity_id=lead.id,
        metadata=change,
    )
    _stage_event(lead, previous, lead.stage)
    return Forward.MOVED


def outcome_token(lead_id: UUID, outcome: str) -> str:
    return signing.dumps({"l": str(lead_id), "o": outcome}, salt=OUTCOME_SALT)


def _outcome_link(lead_id: UUID, outcome: str) -> str:
    return f"{settings.SITE_BASE_URL}/retorno#{outcome_token(lead_id, outcome)}"


def _phone(digits: str) -> str:
    if digits.startswith("55") and len(digits) in (12, 13):
        return f"+55 ({digits[2:4]}) {digits[4:-4]}-{digits[-4:]}"
    return f"+{digits}"


def email_law_firm(organization_id: UUID, lead_id: UUID) -> bool:
    """Avisa o escritório. Levanta erro de envio para o outbox tentar de novo."""
    lead = (
        Lead.objects.select_related("attribution")
        .filter(pk=lead_id, organization_id=organization_id, stage=Lead.Stage.FORWARDED)
        .first()
    )
    contact = law_firm_contact(organization_id)
    if lead is None or contact is None or not contact.notification_emails:
        if lead is not None:
            logger.error("auto_forward.no_law_firm_contact", extra={"lead_id": str(lead_id)})
        return False
    if active_grant(lead.id, Purpose.LAW_FIRM_SHARING, Channel.NONE) is None:
        return False  # autorização revogada antes do envio
    attribution = getattr(lead, "attribution", None)
    campaign = "Sem campanha identificada"
    if attribution and attribution.campaign_id:
        name, _utm = campaign_names(organization_id).get(str(attribution.campaign_id), ("", ""))
        campaign = name or campaign
    elif attribution and attribution.utm_source:
        campaign = f"Origem: {attribution.utm_source}"
    brand = settings.BRAND_NAME
    when = timezone.localtime(lead.created_at).strftime("%d/%m/%Y %H:%M")
    body = (
        f"Novo médico pelo site {brand}.\n\n"
        f"Protocolo: {lead.protocol}\n"
        f"Nome: {lead.full_name}\n"
        f"WhatsApp: {_phone(lead.phone) if lead.phone else 'não informado'}\n"
        f"UF: {lead.uf}\n"
        f"Campanha: {campaign}\n"
        f"Data: {when}\n\n"
        "Ele foi levado ao WhatsApp de atendimento com a mensagem pronta:\n"
        f'"{whatsapp_greeting(lead.protocol or "")}"\n'
        "Se a mensagem não chegar, chame o médico pelo botão em Captados no painel.\n"
        "O médico autorizou o envio destes dados ao consultor e, para avaliação, aos "
        "advogados parceiros.\n\n"
        "Depois do atendimento, registre o resultado com um clique (opcional; só números "
        "agregados voltam para nós):\n\n"
        f"Contratou: {_outcome_link(lead.id, 'hired')}\n"
        f"Não seguiu: {_outcome_link(lead.id, 'not_followed')}\n"
    )
    send_mail(
        subject=f"{brand} · Novo médico · protocolo {lead.protocol}",
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=contact.notification_emails,
    )
    audit(
        "lead.law_firm_notified",
        organization_id=organization_id,
        entity_type="lead",
        entity_id=lead.id,
        metadata={"recipients": len(contact.notification_emails)},
    )
    return True


# --- retorno do escritório ------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class OutcomeResult:
    protocol: str
    outcome: str


@transaction.atomic
def record_outcome(token: str) -> OutcomeResult:
    try:
        data = signing.loads(token, salt=OUTCOME_SALT, max_age=OUTCOME_MAX_AGE)
        lead_id, outcome = UUID(data["l"]), str(data["o"])
    except signing.SignatureExpired as exc:
        raise OutcomeError("Este link expirou.") from exc
    except (signing.BadSignature, KeyError, TypeError, ValueError) as exc:
        raise OutcomeError("Link inválido.") from exc
    target = OUTCOMES.get(outcome)
    lead = Lead.objects.select_for_update().filter(pk=lead_id).first()
    if target is None or lead is None:
        raise OutcomeError("Link inválido.")
    if lead.stage not in OUTCOME_FROM:
        raise OutcomeError("Este pedido não está mais com o escritório.")
    if lead.stage != target:
        previous, lead.stage = lead.stage, target
        lead.save(update_fields=["stage", "updated_at"])
        change = {"from": previous, "to": target}
        LeadActivity.objects.create(
            lead=lead, kind=LeadActivity.Kind.STAGE_CHANGED, data={**change, "by": "law_firm_link"}
        )
        audit(
            "lead.outcome_reported",
            organization_id=lead.organization_id,
            entity_type="lead",
            entity_id=lead.id,
            metadata={**change, "outcome": outcome},
        )
        _stage_event(lead, previous, target)
    return OutcomeResult(protocol=lead.protocol or "", outcome=outcome)


# --- resumo semanal ---------------------------------------------------------------------


def weekly_numbers(organization_id: UUID, now: Any = None) -> dict[str, int]:
    """Só contagens: nenhum nome, telefone ou e-mail."""
    end = now or timezone.now()
    start = end - timedelta(days=7)
    created = Lead.objects.filter(organization_id=organization_id, created_at__gte=start)
    week = created.aggregate(
        leads=Count("id"),
        forwarded=Count("id", filter=~Q(stage=Lead.Stage.NEW)),
    )
    outcomes = LeadActivity.objects.filter(
        lead__organization_id=organization_id,
        occurred_at__gte=start,
        kind=LeadActivity.Kind.STAGE_CHANGED,
        data__by="law_firm_link",
    )
    return {
        "leads": week["leads"],
        "forwarded": week["forwarded"],
        "hired": outcomes.filter(data__to=Lead.Stage.HIRED).count(),
        "not_followed": outcomes.filter(data__to=Lead.Stage.CLOSED).count(),
        "total": Lead.objects.filter(organization_id=organization_id).count(),
    }


def weekly_breakdown(organization_id: UUID, now: Any = None) -> tuple[list[str], list[str]]:
    """Leads da semana por campanha e por UF (só contagens)."""
    start = (now or timezone.now()) - timedelta(days=7)
    created = Lead.objects.filter(organization_id=organization_id, created_at__gte=start)
    names = campaign_names(organization_id)
    by_campaign = []
    for row in created.values("attribution__campaign_id").annotate(n=Count("id")).order_by("-n"):
        cid = row["attribution__campaign_id"]
        label = names.get(str(cid), ("", ""))[0] if cid else ""
        by_campaign.append(f"{label or 'Sem campanha aprovada'}: {row['n']}")
    by_uf = [
        f"{row['uf']}: {row['n']}"
        for row in created.values("uf").annotate(n=Count("id")).order_by("-n", "uf")
    ]
    return by_campaign, by_uf


def send_weekly_summary(organization_id: UUID) -> bool:
    recipients = member_emails(organization_id, ["ADMIN"])
    if not recipients:
        return False
    n = weekly_numbers(organization_id)
    by_campaign, by_uf = weekly_breakdown(organization_id)
    brand = settings.BRAND_NAME
    body = (
        f"Resumo dos últimos 7 dias no {brand}:\n\n"
        f"Médicos captados: {n['leads']}\n"
        f"Encaminhados ao escritório: {n['forwarded']}\n"
        f"Retornos do escritório: {n['hired']} contrataram, {n['not_followed']} não seguiram\n"
        f"Total desde o início: {n['total']}\n\n"
        "Por campanha:\n" + ("\n".join(by_campaign) or "nenhum") + "\n\n"
        "Por UF:\n" + ("\n".join(by_uf) or "nenhum") + "\n\n"
        f"Detalhes no painel: {settings.PANEL_BASE_URL}/painel/captados\n"
    )
    send_mail(
        subject=f"{brand} · Resumo da semana",
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=recipients,
    )
    audit("lead.weekly_summary_sent", organization_id=organization_id, metadata=n)
    return True
