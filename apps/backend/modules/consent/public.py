"""API pública síncrona do módulo consent.

Outros módulos só podem importar deste arquivo e de `events.py`.

- `grant` / `revoke`: registram o ato (append-only).
- `active_grant`: o registro que autoriza uma comunicação; None bloqueia o envio.
- `make_preferences_token`: link para o titular gerenciar as próprias autorizações.
"""

from .models import Channel, Purpose, Source
from .services import (
    ConsentError,
    ConsentState,
    active_grant,
    current_state,
    current_text,
    grant,
    make_preferences_token,
    preview_drafts,
    revoke,
    subjects_with_active_grant,
)

__all__ = [
    "Channel",
    "ConsentError",
    "ConsentState",
    "Purpose",
    "Source",
    "active_grant",
    "current_state",
    "current_text",
    "grant",
    "make_preferences_token",
    "preview_drafts",
    "revoke",
    "subjects_with_active_grant",
]
