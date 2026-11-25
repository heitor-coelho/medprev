"""Portas para infraestrutura assíncrona (ADR-004).

Os módulos dependem destas interfaces, não do Celery. As implementações
ficam em `shared.infrastructure` e são escolhidas pelos settings
EVENT_PUBLISHER e TASK_RUNNER.
"""

from typing import Any, Protocol

from .events import EventEnvelope


class EventPublisher(Protocol):
    def publish(self, envelope: EventEnvelope) -> None:
        """Entrega o evento ao broker. Deve levantar exceção se não conseguir."""


class TaskRunner(Protocol):
    def enqueue(self, task_name: str, *args: Any, **kwargs: Any) -> None:
        """Agenda uma tarefa pelo nome registrado."""
