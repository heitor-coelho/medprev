"""Gravação no outbox, relay para o broker e política de novas tentativas."""

import logging
import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string

from shared.domain.events import DomainEvent
from shared.domain.ports import EventPublisher
from shared.utilities.logging import find_sensitive_keys, redact

from .models import LAST_ERROR_MAX, OutboxEvent
from .signals import event_dead

logger = logging.getLogger(__name__)

READY_STATUSES = (OutboxEvent.Status.PENDING, OutboxEvent.Status.FAILED)


class OutboxError(Exception):
    pass


def publish_event(event: DomainEvent) -> OutboxEvent:
    """Grava o evento na transação corrente. Ele só sai se a transação confirmar."""
    if not transaction.get_connection().in_atomic_block:
        raise OutboxError("publish_event precisa rodar dentro de transaction.atomic().")
    sensitive = find_sensitive_keys(dict(event.payload))
    if sensitive:
        raise OutboxError(f"Payload de evento com dado pessoal: {', '.join(sensitive)}.")
    return OutboxEvent.objects.create(
        event_type=event.event_type,
        aggregate_type=event.aggregate_type,
        aggregate_id=event.aggregate_id,
        payload=dict(event.payload),
    )


def get_event_publisher() -> EventPublisher:
    publisher: EventPublisher = import_string(settings.EVENT_PUBLISHER)()
    return publisher


def backoff_delay(attempts: int) -> timedelta:
    """Backoff exponencial com jitter: metade fixa, metade aleatória."""
    base: int = settings.OUTBOX_BACKOFF_BASE_SECONDS
    cap: int = settings.OUTBOX_BACKOFF_MAX_SECONDS
    ceiling = min(cap, base * 2 ** max(attempts - 1, 0))
    half = ceiling // 2
    return timedelta(seconds=half + secrets.randbelow(ceiling - half + 1))


@dataclass(frozen=True, slots=True)
class RelayResult:
    published: int = 0
    failed: int = 0
    dead: int = 0


def relay_pending(publisher: EventPublisher | None = None) -> RelayResult:
    """Publica um lote de eventos prontos.

    `SKIP LOCKED` deixa vários relays rodarem juntos sem pegar o mesmo evento.
    Se o processo cair entre publicar e confirmar, o evento sai de novo:
    a entrega é "pelo menos uma vez" e os consumidores são idempotentes.
    """
    publisher = publisher or get_event_publisher()
    published = failed = dead = 0
    now = timezone.now()
    with transaction.atomic():
        batch = list(
            OutboxEvent.objects.select_for_update(skip_locked=True)
            .filter(status__in=READY_STATUSES, available_at__lte=now)
            .order_by("available_at", "id")[: settings.OUTBOX_BATCH_SIZE]
        )
        for event in batch:
            try:
                publisher.publish(event.to_envelope())
            except Exception as exc:  # qualquer falha do broker conta como tentativa
                if _register_failure(event, exc):
                    dead += 1
                else:
                    failed += 1
                continue
            # Só marca se ninguém registrou falha de entrega nesse meio-tempo
            # (consumidor rodando de forma síncrona, por exemplo).
            OutboxEvent.objects.filter(pk=event.pk, attempts=event.attempts).update(
                status=OutboxEvent.Status.PUBLISHED, published_at=timezone.now()
            )
            published += 1
    if failed or dead:
        logger.warning(
            "outbox.relay_failures", extra={"published": published, "failed": failed, "dead": dead}
        )
    return RelayResult(published=published, failed=failed, dead=dead)


def record_delivery_failure(event_id: str | UUID, exc: BaseException) -> None:
    """Um consumidor falhou: o evento volta para a fila do relay com backoff.

    Os handlers que já tinham processado o evento são pulados na próxima
    entrega (ProcessedEvent). Assim o broker não precisa de mensagens com
    atraso, que filas quorum não suportam bem.
    """
    with transaction.atomic():
        event = OutboxEvent.objects.select_for_update().filter(pk=event_id).first()
        if event is None or event.status == OutboxEvent.Status.DEAD:
            return
        _register_failure(event, exc)


def _register_failure(event: OutboxEvent, exc: BaseException) -> bool:
    """Conta a tentativa e agenda a próxima. Retorna True se o evento virou DEAD."""
    event.attempts += 1
    event.last_error = redact(f"{type(exc).__name__}: {exc}")[:LAST_ERROR_MAX]
    if event.attempts >= settings.OUTBOX_MAX_ATTEMPTS:
        event.status = OutboxEvent.Status.DEAD
        event.save(update_fields=["attempts", "last_error", "status"])
        logger.error(
            "outbox.event_dead",
            extra={
                "event_id": str(event.id),
                "event_type": event.event_type,
                "attempts": event.attempts,
            },
        )
        event_dead.send(
            sender=OutboxEvent,
            event_id=str(event.id),
            event_type=event.event_type,
            attempts=event.attempts,
        )
        return True
    event.status = OutboxEvent.Status.FAILED
    event.available_at = timezone.now() + backoff_delay(event.attempts)
    event.save(update_fields=["attempts", "last_error", "status", "available_at"])
    return False
