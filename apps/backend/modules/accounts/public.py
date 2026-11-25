"""API pública do módulo accounts.

Outros módulos usam daqui as permissões por papel e o vínculo ativo da sessão.
"""

from collections.abc import Iterable
from uuid import UUID

from .models import ACTIVE_MEMBERSHIP, Membership, User
from .permissions import HasActiveMembership, Role, current_membership, require_roles
from .services import active_membership


def user_names(user_ids: Iterable[UUID]) -> dict[UUID, str]:
    """Nome de exibição dos usuários (para responsáveis e autores no histórico)."""
    ids = {i for i in user_ids if i}
    return dict(User.objects.filter(pk__in=ids).values_list("id", "name"))


def is_active_member(organization_id: UUID, user_id: UUID, roles: Iterable[str]) -> bool:
    return Membership.objects.filter(
        ACTIVE_MEMBERSHIP, organization_id=organization_id, user_id=user_id, role__in=list(roles)
    ).exists()


def members(organization_id: UUID, roles: Iterable[str]) -> list[tuple[UUID, str, str]]:
    """(id, nome, papel) dos membros ativos com os papéis pedidos."""
    qs = Membership.objects.filter(
        ACTIVE_MEMBERSHIP, organization_id=organization_id, role__in=list(roles)
    ).select_related("user")
    return [(m.user_id, m.user.name, m.role) for m in qs.order_by("user__name")]


def member_emails(organization_id: UUID, roles: Iterable[str]) -> list[str]:
    """E-mails dos membros ativos com os papéis pedidos (avisos internos)."""
    qs = Membership.objects.filter(
        ACTIVE_MEMBERSHIP, organization_id=organization_id, role__in=list(roles)
    ).select_related("user")
    return sorted({m.user.email for m in qs})


__all__ = [
    "HasActiveMembership",
    "Membership",
    "Role",
    "active_membership",
    "current_membership",
    "is_active_member",
    "member_emails",
    "members",
    "require_roles",
    "user_names",
]
