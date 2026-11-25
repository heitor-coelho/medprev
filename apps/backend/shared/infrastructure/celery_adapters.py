"""Implementações das portas EventPublisher e TaskRunner com Celery (ADR-004)."""

from typing import Any

from celery import current_app
from django.conf import settings
from django.db import transaction
from django.utils.module_loading import import_string

from shared.domain.events import EventEnvelope
from shared.domain.ports import TaskRunner

DELIVER_TASK = "outbox.deliver"


def _task(name: str) -> Any:
    """Busca a tarefa pelo nome. Fora do worker o Celery só descobre os
    `tasks.py` sob demanda, então forçamos a importação na primeira vez."""
    if name not in current_app.tasks:
        current_app.loader.import_default_modules()
    return current_app.tasks[name]


class CeleryEventPublisher:
    """Publica o evento no RabbitMQ como mensagem da tarefa `outbox.deliver`.

    `retry=False`: com o broker fora do ar a falha volta na hora e o relay
    agenda nova tentativa pelo banco, em vez de travar o lote.
    """

    def publish(self, envelope: EventEnvelope) -> None:
        _task(DELIVER_TASK).apply_async(args=[envelope.as_dict()], retry=False)


class CeleryTaskRunner:
    def enqueue(self, task_name: str, *args: Any, **kwargs: Any) -> None:
        _task(task_name).apply_async(args=args, kwargs=kwargs)


def get_task_runner() -> TaskRunner:
    runner: TaskRunner = import_string(settings.TASK_RUNNER)()
    return runner


def enqueue_on_commit(task_name: str, *args: Any, **kwargs: Any) -> None:
    """Agenda a tarefa só depois que a transação corrente confirmar."""
    transaction.on_commit(lambda: get_task_runner().enqueue(task_name, *args, **kwargs))
