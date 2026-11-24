"""API pública do módulo audit: o único jeito de gravar na trilha de auditoria."""

from typing import Any
from uuid import UUID

from django.http import HttpRequest

from shared.infrastructure.request import client_ip
from shared.utilities.correlation import get_correlation_id
from shared.utilities.logging import redact_mapping

from .models import AuditLog


def record(
    action: str,
    *,
    actor_id: UUID | None = None,
    organization_id: UUID | None = None,
    entity_type: str = "",
    entity_id: str | UUID = "",
    request: HttpRequest | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Registra uma ação. `metadata` passa por remoção de dados pessoais."""
    AuditLog.objects.create(
        action=action,
        actor_id=actor_id,
        organization_id=organization_id,
        entity_type=entity_type,
        entity_id=str(entity_id),
        ip=client_ip(request) if request is not None else None,
        correlation_id=get_correlation_id() or "",
        metadata=redact_mapping(metadata or {}),
    )
