import logging
from datetime import timedelta

import pytest
from django.db import transaction
from django.test import override_settings
from django.utils import timezone

from shared.domain.events import DomainEvent, EventEnvelope
from shared.infrastructure.outbox import consumers
from shared.infrastructure.outbox.models import OutboxEvent, ProcessedEvent
from shared.infrastructure.outbox.service import (
    OutboxError,
    backoff_delay,
    publish_event,
    relay_pending,
)
from shared.infrastructure.outbox.signals import event_dead
from shared.infrastructure.outbox.tasks import deliver_event

pytestmark = pytest.mark.django_db


class FakePublisher:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.sent: list[EventEnvelope] = []

    def publish(self, envelope: EventEnvelope) -> None:
        if self.fail:
            raise ConnectionError("broker fora do ar")
        self.sent.append(envelope)


def make_event(**overrides: object) -> DomainEvent:
    data: dict[str, object] = {
        "event_type": "teste.criado",
        "aggregate_type": "teste",
        "aggregate_id": "abc",
        "payload": {"stage": "novo"},
    }
    data.update(overrides)
    return DomainEvent(**data)  # type: ignore[arg-type]


def save_event(**overrides: object) -> OutboxEvent:
    with transaction.atomic():
        return publish_event(make_event(**overrides))


# --- gravação -------------------------------------------------------------


class RollbackError(Exception):
    pass


def _save_then_fail() -> None:
    with transaction.atomic():
        publish_event(make_event())
        raise RollbackError


def test_event_is_not_saved_when_transaction_rolls_back():
    with pytest.raises(RollbackError):
        _save_then_fail()
    assert not OutboxEvent.objects.exists()


def test_publish_requires_an_open_transaction(monkeypatch):
    # Teste transacional de verdade não dá: o flush esbarra no trigger
    # append-only da auditoria. Simulamos a conexão em autocommit.
    monkeypatch.setattr(transaction.get_connection(), "in_atomic_block", False)
    with pytest.raises(OutboxError, match=r"transaction\.atomic"):
        publish_event(make_event())
    assert not OutboxEvent.objects.exists()


def test_payload_with_personal_data_is_rejected():
    with pytest.raises(OutboxError, match=r"contato\.email"), transaction.atomic():
        publish_event(make_event(payload={"contato": {"email": "x@y.com"}}))
    assert not OutboxEvent.objects.exists()


def test_saving_does_not_touch_the_broker():
    """Broker fora do ar não impede gravar: publish_event só escreve no banco."""
    event = save_event()
    assert event.status == OutboxEvent.Status.PENDING
    assert event.attempts == 0


# --- relay ----------------------------------------------------------------


def test_relay_publishes_and_marks_published():
    event = save_event()
    publisher = FakePublisher()
    result = relay_pending(publisher)
    event.refresh_from_db()
    assert result.published == 1
    assert event.status == OutboxEvent.Status.PUBLISHED
    assert event.published_at is not None
    assert publisher.sent[0].event_id == str(event.id)
    assert publisher.sent[0].payload == {"stage": "novo"}
    assert relay_pending(publisher).published == 0  # não publica de novo


def test_relay_skips_events_not_yet_available():
    event = save_event()
    OutboxEvent.objects.filter(pk=event.pk).update(
        available_at=timezone.now() + timedelta(minutes=1)
    )
    assert relay_pending(FakePublisher()).published == 0


def test_broker_failure_schedules_retry_with_backoff():
    event = save_event()
    before = timezone.now()
    result = relay_pending(FakePublisher(fail=True))
    event.refresh_from_db()
    assert result.failed == 1
    assert event.status == OutboxEvent.Status.FAILED
    assert event.attempts == 1
    assert event.available_at > before
    assert "ConnectionError" in event.last_error

    # Quando chega a hora, a próxima rodada publica.
    OutboxEvent.objects.filter(pk=event.pk).update(available_at=timezone.now())
    assert relay_pending(FakePublisher()).published == 1


@override_settings(OUTBOX_MAX_ATTEMPTS=3)
def test_event_becomes_dead_after_max_attempts(caplog):
    event = save_event()
    publisher = FakePublisher(fail=True)
    signals: list[dict[str, object]] = []

    def on_dead(sender: object, **kwargs: object) -> None:
        signals.append(kwargs)

    event_dead.connect(on_dead)
    try:
        with caplog.at_level(logging.ERROR, logger="shared.infrastructure.outbox.service"):
            for _ in range(3):
                OutboxEvent.objects.filter(pk=event.pk).update(available_at=timezone.now())
                relay_pending(publisher)
    finally:
        event_dead.disconnect(on_dead)
    event.refresh_from_db()
    assert event.status == OutboxEvent.Status.DEAD
    assert event.attempts == 3
    assert any(r.getMessage() == "outbox.event_dead" for r in caplog.records)
    assert len(signals) == 1
    assert signals[0]["event_id"] == str(event.id)
    assert signals[0]["attempts"] == 3
    # A auditoria (que escuta este sinal) é testada em modules/audit/tests.

    OutboxEvent.objects.filter(pk=event.pk).update(available_at=timezone.now())
    assert relay_pending(FakePublisher()).published == 0  # DEAD não volta sozinho


@override_settings(OUTBOX_BACKOFF_BASE_SECONDS=5, OUTBOX_BACKOFF_MAX_SECONDS=3600)
def test_backoff_grows_exponentially_with_jitter_and_cap():
    for attempts, ceiling in [(1, 5), (2, 10), (3, 20), (5, 80), (20, 3600)]:
        for _ in range(20):
            delay = backoff_delay(attempts).total_seconds()
            assert ceiling // 2 <= delay <= ceiling


# --- consumidores ---------------------------------------------------------


@pytest.fixture
def registered():
    calls: list[str] = []

    def first(envelope: EventEnvelope) -> None:
        calls.append(f"first:{envelope.event_id}")

    consumers.event_handler("teste.criado")(first)
    yield calls, first
    consumers.unregister("teste.criado", first)


def test_consumer_processes_each_event_once(registered):
    calls, _ = registered
    envelope = save_event().to_envelope()
    consumers.dispatch(envelope)
    consumers.dispatch(envelope)  # entrega repetida pelo broker
    assert calls == [f"first:{envelope.event_id}"]
    assert ProcessedEvent.objects.filter(event_id=envelope.event_id).count() == 1


def test_failed_handler_is_retried_and_successful_ones_are_skipped(registered):
    calls, _ = registered
    state = {"fail": True}

    def flaky(envelope: EventEnvelope) -> None:
        if state["fail"]:
            raise RuntimeError("serviço externo indisponível")
        calls.append("flaky")

    consumers.event_handler("teste.criado")(flaky)
    try:
        event = save_event()
        relay_pending(FakePublisher())
        deliver_event(event.to_envelope().as_dict())  # first ok, flaky falha

        event.refresh_from_db()
        assert event.status == OutboxEvent.Status.FAILED
        assert event.attempts == 1
        assert "RuntimeError" in event.last_error
        assert not ProcessedEvent.objects.filter(handler__endswith="flaky").exists()

        state["fail"] = False
        OutboxEvent.objects.filter(pk=event.pk).update(available_at=timezone.now())
        publisher = FakePublisher()
        relay_pending(publisher)
        deliver_event(publisher.sent[0].as_dict())
        assert calls == [f"first:{event.id}", "flaky"]  # first não rodou de novo
    finally:
        consumers.unregister("teste.criado", flaky)


def test_end_to_end_with_celery_publisher(registered):
    """Relay -> Celery (modo síncrono nos testes) -> handler."""
    calls, _ = registered
    event = save_event()
    assert relay_pending().published == 1  # usa EVENT_PUBLISHER dos settings
    event.refresh_from_db()
    assert event.status == OutboxEvent.Status.PUBLISHED
    assert calls == [f"first:{event.id}"]
