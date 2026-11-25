import logging
from dataclasses import asdict
from typing import Any

from celery import shared_task

from shared.domain.events import EventEnvelope
from shared.infrastructure.celery_adapters import DELIVER_TASK

from .consumers import dispatch
from .service import record_delivery_failure, relay_pending

logger = logging.getLogger(__name__)

RELAY_TASK = "outbox.relay"


@shared_task(name=RELAY_TASK, ignore_result=True)
def relay_outbox() -> dict[str, int]:
    """Roda pelo Celery Beat a cada poucos segundos."""
    return asdict(relay_pending())


@shared_task(name=DELIVER_TASK, ignore_result=True)
def deliver_event(data: dict[str, Any]) -> None:
    """Consome um evento vindo do broker e chama os handlers registrados."""
    envelope = EventEnvelope.from_dict(data)
    try:
        dispatch(envelope)
    except Exception as exc:
        logger.warning(
            "outbox.delivery_failed",
            extra={"event_id": envelope.event_id, "event_type": envelope.event_type},
        )
        record_delivery_failure(envelope.event_id, exc)
