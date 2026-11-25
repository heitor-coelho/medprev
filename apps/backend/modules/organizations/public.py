"""API pública do módulo organizations."""

from dataclasses import dataclass
from uuid import UUID

from django.conf import settings

from .models import LawFirmContact, Organization

OrganizationType = Organization.Type


@dataclass(frozen=True, slots=True)
class OrganizationDTO:
    id: UUID
    name: str
    type: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class LawFirmContactDTO:
    name: str
    whatsapp_number: str
    notification_emails: list[str]


def _to_dto(org: Organization) -> OrganizationDTO:
    return OrganizationDTO(id=org.id, name=org.name, type=org.type, is_active=org.is_active)


def get_organization(organization_id: UUID) -> OrganizationDTO | None:
    org = Organization.objects.filter(pk=organization_id).first()
    return _to_dto(org) if org else None


def create_organization(name: str, type: str, cnpj: str | None = None) -> OrganizationDTO:
    org = Organization.objects.create(name=name, type=type, cnpj=cnpj)
    return _to_dto(org)


def law_firm_contact(operator_id: UUID) -> LawFirmContactDTO | None:
    """Escritório parceiro da operação. Variável de ambiente só vale em desenvolvimento."""
    contact = (
        LawFirmContact.objects.select_related("law_firm")
        .filter(operator_id=operator_id, law_firm__is_active=True)
        .first()
    )
    if contact is not None:
        return LawFirmContactDTO(
            name=contact.law_firm.name,
            whatsapp_number=contact.whatsapp_number,
            notification_emails=list(contact.notification_emails),
        )
    if settings.DEBUG and settings.LAW_FIRM_DEV_WHATSAPP:
        return LawFirmContactDTO(
            name="Escritório (desenvolvimento)",
            whatsapp_number=settings.LAW_FIRM_DEV_WHATSAPP,
            notification_emails=list(settings.LAW_FIRM_DEV_EMAILS),
        )
    return None
