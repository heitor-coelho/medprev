"""Entrada de leads pelo formulário público do site."""

import logging
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.utils import timezone

from modules.acquisition.public import approved_campaign
from modules.audit.public import record as audit
from modules.consent.public import Channel, Purpose, Source, current_text, grant
from shared.domain.events import DomainEvent
from shared.exceptions import DomainError
from shared.infrastructure.outbox.service import publish_event
from shared.utilities.fingerprint import fingerprint, normalize_email, normalize_phone

from . import events
from .models import Lead, LeadActivity, LeadAttribution

logger = logging.getLogger(__name__)

FORM_SALT = "crm.lead_form"
FORM_VERSION = "landing-v3"

# (chave no formulário, finalidade, canal). As obrigatórias formam uma única caixa.
REQUIRED_CONSENTS = (
    ("contact_email", Purpose.SERVICE_CONTACT, Channel.EMAIL),
    ("law_firm", Purpose.LAW_FIRM_SHARING, Channel.NONE),
)
OPTIONAL_CONSENTS = {
    "whatsapp": (Purpose.SERVICE_CONTACT, Channel.WHATSAPP),
    "educational": (Purpose.EDUCATIONAL_CONTENT, Channel.EMAIL),
}


class LeadFormError(DomainError):
    pass


class FormUnavailableError(LeadFormError):
    pass


class StaleConsentTextError(LeadFormError):
    pass


# --- formulário ------------------------------------------------------------------


def public_organization_id() -> UUID:
    org = getattr(settings, "PUBLIC_ORGANIZATION_ID", "")
    if not org:
        raise FormUnavailableError("Formulário indisponível no momento.")
    return UUID(str(org))


@dataclass(frozen=True, slots=True)
class TextDTO:
    id: UUID
    version: int
    body: str


@dataclass(frozen=True, slots=True)
class FormDefinition:
    form_token: str
    required: list[TextDTO]
    whatsapp: TextDTO | None
    educational: TextDTO | None


def _dto(organization_id: UUID, purpose: str, channel: str) -> TextDTO | None:
    text = current_text(organization_id, purpose, channel)
    return TextDTO(id=text.id, version=text.version, body=text.body) if text else None


def form_definition() -> FormDefinition:
    """Textos aprovados que o formulário deve exibir, mais o token anti-robô."""
    org = public_organization_id()
    required = [_dto(org, p, c) for _, p, c in REQUIRED_CONSENTS]
    if any(t is None for t in required):
        raise FormUnavailableError("Formulário indisponível: textos de autorização não aprovados.")
    token = signing.dumps({"t": time.time()}, salt=FORM_SALT)
    return FormDefinition(
        form_token=token,
        required=[t for t in required if t is not None],
        whatsapp=_dto(org, *OPTIONAL_CONSENTS["whatsapp"]),
        educational=_dto(org, *OPTIONAL_CONSENTS["educational"]),
    )


def check_form_token(token: str) -> None:
    try:
        data = signing.loads(token, salt=FORM_SALT, max_age=settings.LEAD_FORM_MAX_AGE_SECONDS)
        elapsed = time.time() - float(data["t"])
    except signing.SignatureExpired as exc:
        raise LeadFormError("O formulário expirou. Recarregue a página e envie de novo.") from exc
    except (signing.BadSignature, KeyError, TypeError, ValueError) as exc:
        raise LeadFormError("Não foi possível validar o formulário. Recarregue a página.") from exc
    if elapsed < settings.LEAD_FORM_MIN_SECONDS:
        raise LeadFormError("Envio rápido demais. Confira os dados e envie de novo.")


# --- envio --------------------------------------------------------------------------


@dataclass(slots=True)
class Submission:
    full_name: str
    email: str
    uf: str
    income_sources: str
    phone: str = ""
    accept_required: bool = False
    whatsapp: bool = False
    educational: bool = False
    shown_text_ids: list[UUID] = field(default_factory=list)
    attribution: dict[str, str] = field(default_factory=dict)
    evidence: dict[str, Any] = field(default_factory=dict)


def _referrer_host(referrer: str) -> str:
    try:
        return (urlsplit(referrer).hostname or "")[:255]
    except ValueError:
        return ""


def _check_texts(org: UUID, sub: Submission) -> list[tuple[str, str]]:
    """Consentimentos a registrar, conferindo que o médico viu o texto em vigor."""
    if not sub.accept_required:
        raise LeadFormError("Marque a autorização obrigatória para enviar.")
    wanted: list[tuple[str, str]] = [(p, c) for _, p, c in REQUIRED_CONSENTS]
    if sub.whatsapp:
        if not sub.phone:
            raise LeadFormError("Informe o celular para receber mensagens pelo WhatsApp.")
        wanted.append(OPTIONAL_CONSENTS["whatsapp"])
    if sub.educational:
        wanted.append(OPTIONAL_CONSENTS["educational"])
    shown = set(sub.shown_text_ids)
    for purpose, channel in wanted:
        text = current_text(org, purpose, channel)
        if text is None:
            raise FormUnavailableError("Esta autorização não está disponível no momento.")
        if text.id not in shown:
            raise StaleConsentTextError(
                "Os textos de autorização foram atualizados. Recarregue a página e confira."
            )
    return wanted


@transaction.atomic
def submit(sub: Submission) -> Lead:
    org = public_organization_id()
    consents = _check_texts(org, sub)
    email = normalize_email(sub.email)
    email_fp = fingerprint("email", email)
    phone = normalize_phone(sub.phone) if sub.phone else ""

    lead = (
        Lead.objects.select_for_update()
        .filter(organization_id=org, email_fingerprint=email_fp)
        .first()
    )
    created = lead is None
    if lead is None:
        lead = Lead.objects.create(
            organization_id=org,
            full_name=sub.full_name.strip(),
            email=email,
            email_fingerprint=email_fp,
            phone=phone,
            phone_fingerprint=fingerprint("phone", phone) if phone else "",
            uf=sub.uf,
            income_sources=sub.income_sources,
        )
        _attribute(org, lead, sub.attribution)
    else:
        lead.submissions += 1
        lead.last_submitted_at = timezone.now()
        fields = ["submissions", "last_submitted_at", "updated_at"]
        if phone and not lead.phone:
            lead.phone = phone
            lead.phone_fingerprint = fingerprint("phone", phone)
            fields += ["phone", "phone_fingerprint"]
        lead.save(update_fields=fields)

    LeadActivity.objects.create(
        lead=lead,
        kind=LeadActivity.Kind.CREATED if created else LeadActivity.Kind.RESUBMITTED,
        data={"consents": [f"{p}/{c}" for p, c in consents]},
    )

    evidence = {**sub.evidence, "form_version": FORM_VERSION}
    for purpose, channel in consents:
        grant(
            organization_id=org,
            subject_id=lead.id,
            purpose=purpose,
            channel=channel,
            source=Source.WEB_FORM,
            evidence=evidence,
        )

    attribution = getattr(lead, "attribution", None)
    payload = {
        "organization_id": str(org),
        "uf": lead.uf,
        "income_sources": lead.income_sources,
        "utm_source": attribution.utm_source if attribution else "",
        "campaign_id": str(attribution.campaign_id)
        if attribution and attribution.campaign_id
        else "",
    }
    publish_event(
        DomainEvent(
            event_type=events.LEAD_CREATED if created else events.LEAD_RESUBMITTED,
            aggregate_type="lead",
            aggregate_id=str(lead.id),
            payload=payload,
        )
    )
    audit(
        "lead.created" if created else "lead.resubmitted",
        organization_id=org,
        entity_type="lead",
        entity_id=lead.id,
        metadata={"uf": lead.uf, "consents": [f"{p}/{c}" for p, c in consents]},
    )
    return lead


def _attribute(org: UUID, lead: Lead, data: dict[str, str]) -> None:
    def clean(key: str) -> str:
        return (data.get(key) or "").strip()[:100]

    utm_campaign = clean("utm_campaign")
    campaign = approved_campaign(org, utm_campaign) if utm_campaign else None
    LeadAttribution.objects.create(
        lead=lead,
        utm_source=clean("utm_source"),
        utm_medium=clean("utm_medium"),
        utm_campaign=utm_campaign,
        utm_term=clean("utm_term"),
        utm_content=clean("utm_content"),
        campaign_id=campaign.id if campaign else None,
        unapproved_campaign=bool(utm_campaign) and campaign is None,
        referrer_host=_referrer_host(data.get("referrer", "")),
        landing_path=(data.get("landing_path") or "")[:200],
    )
    if utm_campaign and campaign is None:
        logger.warning("lead_form.unapproved_campaign", extra={"utm_campaign": utm_campaign})
