"""Consumidores idempotentes de eventos do outbox."""

from collections import defaultdict
from collections.abc import Callable
from functools import wraps

from django.db import transaction

from shared.domain.events import EventEnvelope

from .models import ProcessedEvent

Handler = Callable[[EventEnvelope], None]
IdempotentHandler = Callable[[EventEnvelope], bool]

# event_type -> {nome do handler: handler idempotente}
_registry: defaultdict[str, dict[str, IdempotentHandler]] = defaultdict(dict)


def handler_name(func: Callable[..., object]) -> str:
    return f"{func.__module__}.{func.__qualname__}"


def idempotent_consumer(func: Handler) -> IdempotentHandler:
    """Executa o handler no máximo uma vez por evento.

    A marca em ProcessedEvent e o efeito do handler ficam na mesma transação:
    se o handler falhar, nada é gravado e a próxima entrega tenta de novo.
    Retorna True se processou e False se o evento já tinha sido processado.
    """
    name = handler_name(func)

    @wraps(func)
    def wrapper(envelope: EventEnvelope) -> bool:
        with transaction.atomic():
            _, created = ProcessedEvent.objects.get_or_create(
                event_id=envelope.event_id, handler=name
            )
            if not created:
                return False
            func(envelope)
        return True

    return wrapper


def event_handler(event_type: str) -> Callable[[Handler], Handler]:
    """Registra um handler idempotente para um tipo de evento."""

    def decorator(func: Handler) -> Handler:
        _registry[event_type][handler_name(func)] = idempotent_consumer(func)
        return func

    return decorator


def unregister(event_type: str, func: Handler) -> None:
    _registry[event_type].pop(handler_name(func), None)


def dispatch(envelope: EventEnvelope) -> None:
    """Entrega o evento a todos os handlers registrados para o tipo.

    Cada handler confirma sozinho; se um falhar, os anteriores já ficam
    marcados e não rodam de novo na próxima entrega.
    """
    for handler in list(_registry.get(envelope.event_type, {}).values()):
        handler(envelope)
