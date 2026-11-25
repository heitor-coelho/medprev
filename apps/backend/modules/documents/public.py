"""API pública síncrona do módulo documents.

Outros módulos só podem importar deste arquivo e de `events.py`.
"""

from uuid import UUID

from .services import DocumentError, make_upload_link


def upload_link_path(organization_id: UUID, lead_id: UUID, actor_id: UUID) -> str:
    """Caminho da página de envio com o token (vale 7 dias)."""
    token, _ = make_upload_link(organization_id, lead_id, actor_id)
    return f"/enviar#{token}"


__all__ = ["DocumentError", "upload_link_path"]
