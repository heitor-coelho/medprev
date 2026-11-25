"""API pública síncrona do módulo assessments.

Outros módulos só podem importar deste arquivo e de `events.py`.
"""

from typing import Any
from uuid import UUID

from .services import ANSWER_FIELDS, AssessmentStatus, latest, status


def latest_answers(lead_id: UUID) -> dict[str, Any] | None:
    """Respostas da versão mais recente do questionário (sem parecer)."""
    a = latest(lead_id)
    if a is None:
        return None
    return {"version": a.version, "created_at": a.created_at} | {
        f: getattr(a, f) for f in ANSWER_FIELDS
    }


__all__ = ["AssessmentStatus", "latest_answers", "status"]
