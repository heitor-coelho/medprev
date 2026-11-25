"""Entrada de leads pelo formulário público do site."""

import logging
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote, urlsplit
from uuid import UUID

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.utils import timezone

from modules.acquisition.public import approved_campaign
from modules.audit.public import record as audit
from modules.consent.public import (
    Channel,
    Purpose,
    Source,
    current_text,
    grant,
    preview_drafts,
)
from modules.organizations.public import law_firm_contact
from shared.domain.events import DomainEvent
from shared.exceptions import DomainError
from shared.infrastructure.operation_mode import is_auto, mode
from shared.infrastructure.outbox.service import publish_event
from shared.utilities.fingerprint import fingerprint, normalize_email, normalize_phone

from . import events
from .models import Lead, LeadActivity, LeadAttribution
from .protocol import unique_code

logger = logging.getLogger(__name__)

FORM_SALT = "crm.lead_form"
FORM_VERSION = "landing-v3"

# (chave no formulário, finalidade, canal). As obrigatórias formam uma única caixa.
ASSISTED_REQUIRED = (
    ("contact_email", Purpose.SERVICE_CONTACT, Channel.EMAIL),
    ("law_firm", Purpose.LAW_FIRM_SHARING, Channel.NONE),
)
# Modo automático: o serviço pedido é ser atendido pelo escritório no WhatsApp,
# então a condição é autorizar o envio dos dados a ele. Nada é enviado ao médico.
AUTO_REQUIRED = (("law_firm", Purpose.LAW_FIRM_SHARING, Channel.NONE),)


def required_consents() -> tuple[tuple[str, str, str], ...]:
    return AUTO_REQUIRED if is_auto() else ASSISTED_REQUIRED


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
    mode: str
    preview: bool = False


def _dto(organization_id: UUID, purpose: str, channel: str) -> TextDTO | None:
    text = current_text(organization_id, purpose, channel)
    return TextDTO(id=text.id, version=text.version, body=text.body) if text else None


def form_definition() -> FormDefinition:
    """Textos aprovados que o formulário deve exibir, mais o token anti-robô."""
    org = public_organization_id()
    required = [_dto(org, p, c) for _, p, c in required_consents()]
    if any(t is None for t in required):
        raise FormUnavailableError("Formulário indisponível: textos de autorização não aprovados.")
    if is_auto() and law_firm_contact(org) is None:
        raise FormUnavailableError("Formulário indisponível: escritório parceiro não configurado.")
    token = signing.dumps({"t": time.time()}, salt=FORM_SALT)
    return FormDefinition(
        form_token=token,
        required=[t for t in required if t is not None],
        whatsapp=None if is_auto() else _dto(org, *OPTIONAL_CONSENTS["whatsapp"]),
        educational=_dto(org, *OPTIONAL_CONSENTS["educational"]),
        mode=mode(),
        preview=preview_drafts(),
    )


def whatsapp_greeting(protocol: str) -> str:
    return (
        f"Olá! Acabei de enviar meu pedido pelo site do {settings.BRAND_NAME}. "
        f"Meu protocolo é {protocol}."
    )


def whatsapp_url(organization_id: UUID, protocol: str) -> str | None:
    """Link wa.me do atendimento com a mensagem pronta: só marca e protocolo, sem dado pessoal."""
    contact = law_firm_contact(organization_id)
    if contact is None:
        return None
    text = whatsapp_greeting(protocol)
    return f"https://wa.me/{contact.whatsapp_number}?text={quote(text)}"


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
    if is_auto() and not sub.phone:
        raise LeadFormError("Informe o seu WhatsApp para falar com o escritório.")
    if not is_auto() and not sub.email:
        raise LeadFormError("Informe o seu e-mail.")
    wanted: list[tuple[str, str]] = [(p, c) for _, p, c in required_consents()]
    if sub.whatsapp and not is_auto():
        if not sub.phone:
            raise LeadFormError("Informe o celular para receber mensagens pelo WhatsApp.")
        wanted.append(OPTIONAL_CONSENTS["whatsapp"])
    if sub.educational:
        if not sub.email:
            raise LeadFormError("Informe o e-mail para receber os conteúdos educativos.")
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
    email = normalize_email(sub.email) if sub.email else ""
    email_fp = fingerprint("email", email) if email else ""
    phone = normalize_phone(sub.phone) if sub.phone else ""
    phone_fp = fingerprint("phone", phone) if phone else ""

    # Mesmo médico = mesmo WhatsApp ou mesmo e-mail (pela impressão digital, sem descriptografar).
    # No automático o WhatsApp é o contato principal; no assistido, o e-mail.
    existing = Lead.objects.select_for_update().filter(organization_id=org)
    keys = [("phone_fingerprint", phone_fp), ("email_fingerprint", email_fp)]
    lead = None
    for column, value in keys if is_auto() else reversed(keys):
        if value and lead is None:
            lead = existing.filter(**{column: value}).first()
    created = lead is None
    if lead is None:
        lead = Lead.objects.create(
            organization_id=org,
            protocol=unique_code(lambda c: Lead.objects.filter(protocol=c).exists()),
            full_name=sub.full_name.strip(),
            email=email,
            email_fingerprint=email_fp,
            phone=phone,
            phone_fingerprint=phone_fp,
            uf=sub.uf,
            income_sources=sub.income_sources,
        )
        _attribute(org, lead, sub.attribution)
    else:
        lead.submissions += 1
        lead.last_submitted_at = timezone.now()
        fields = ["submissions", "last_submitted_at", "updated_at"]
        if phone and not lead.phone:
            lead.phone, lead.phone_fingerprint = phone, phone_fp
            fields += ["phone", "phone_fingerprint"]
        if email and not lead.email:
            lead.email, lead.email_fingerprint = email, email_fp
            fields += ["email", "email_fingerprint"]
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
