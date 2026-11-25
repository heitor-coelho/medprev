"""API pública síncrona do módulo crm.

Outros módulos só podem importar deste arquivo e de `events.py`.
"""

from uuid import UUID

from .models import Lead


def lead_exists(organization_id: UUID, lead_id: UUID) -> bool:
    return Lead.objects.filter(organization_id=organization_id, pk=lead_id).exists()


__all__ = ["lead_exists"]
