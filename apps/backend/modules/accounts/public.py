"""API pública do módulo accounts.

Outros módulos usam daqui as permissões por papel e o vínculo ativo da sessão.
"""

from .models import Membership
from .permissions import HasActiveMembership, Role, current_membership, require_roles
from .services import active_membership

__all__ = [
    "HasActiveMembership",
    "Membership",
    "Role",
    "active_membership",
    "current_membership",
    "require_roles",
]
