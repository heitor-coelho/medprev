"""Permissões por papel, sempre no escopo da organização ativa da sessão."""

from typing import Any

from rest_framework.permissions import BasePermission
from rest_framework.request import Request

from .models import Membership
from .services import active_membership

Role = Membership.Role


class HasActiveMembership(BasePermission):
    """Exige usuário autenticado com vínculo ativo na organização da sessão.

    Disponibiliza `request.membership` para a view.
    """

    allowed_roles: frozenset[str] = frozenset(Role.values)
    message = "Sem acesso a esta organização."

    def has_permission(self, request: Request, view: Any) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        membership = active_membership(request._request)
        if membership is None or membership.role not in self.allowed_roles:
            return False
        request.membership = membership  # type: ignore[attr-defined]
        return True


def current_membership(request: Request) -> Membership:
    """Vínculo validado por `HasActiveMembership` nesta requisição."""
    membership = getattr(request, "membership", None)
    if not isinstance(membership, Membership):
        raise RuntimeError("view sem HasActiveMembership/require_roles")
    return membership


def require_roles(*roles: str) -> type[BasePermission]:
    """Fábrica de permissão: `permission_classes = [require_roles(Role.ADMIN)]`."""
    return type(
        f"Requires{'Or'.join(r.title() for r in roles)}",
        (HasActiveMembership,),
        {"allowed_roles": frozenset(roles)},
    )
