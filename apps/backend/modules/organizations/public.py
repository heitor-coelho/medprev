"""API pública do módulo organizations."""

from dataclasses import dataclass
from uuid import UUID

from .models import Organization

OrganizationType = Organization.Type


@dataclass(frozen=True, slots=True)
class OrganizationDTO:
    id: UUID
    name: str
    type: str
    is_active: bool


def _to_dto(org: Organization) -> OrganizationDTO:
    return OrganizationDTO(id=org.id, name=org.name, type=org.type, is_active=org.is_active)


def get_organization(organization_id: UUID) -> OrganizationDTO | None:
    org = Organization.objects.filter(pk=organization_id).first()
    return _to_dto(org) if org else None


def create_organization(name: str, type: str, cnpj: str | None = None) -> OrganizationDTO:
    org = Organization.objects.create(name=name, type=type, cnpj=cnpj)
    return _to_dto(org)
