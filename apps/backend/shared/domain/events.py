"""Evento de domínio: o que os módulos publicam pelo outbox (ADR-003).

O payload carrega identificadores e dados não pessoais. Quem consome busca
o restante pela API pública do módulo dono do dado.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True, kw_only=True)
class DomainEvent:
    event_type: str  # ex.: "crm.lead_created"
    aggregate_type: str  # ex.: "lead"
    aggregate_id: str
    payload: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True, kw_only=True)
class EventEnvelope:
    """Evento já gravado no outbox, como trafega no broker."""

    event_id: str
    event_type: str
    aggregate_type: str
    aggregate_id: str
    payload: dict[str, Any]
    occurred_at: str  # ISO 8601

    def as_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "aggregate_type": self.aggregate_type,
            "aggregate_id": self.aggregate_id,
            "payload": self.payload,
            "occurred_at": self.occurred_at,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> EventEnvelope:
        return cls(
            event_id=str(data["event_id"]),
            event_type=str(data["event_type"]),
            aggregate_type=str(data["aggregate_type"]),
            aggregate_id=str(data["aggregate_id"]),
            payload=dict(data["payload"]),
            occurred_at=str(data["occurred_at"]),
        )
