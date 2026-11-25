import uuid

from django.db import models
from django.utils import timezone

from shared.domain.events import EventEnvelope

LAST_ERROR_MAX = 500


class OutboxEvent(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pendente"
        PUBLISHED = "PUBLISHED", "Publicado"
        FAILED = "FAILED", "Falhou (aguardando nova tentativa)"
        DEAD = "DEAD", "Descartado após várias tentativas"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    aggregate_type = models.CharField(max_length=64)
    aggregate_id = models.CharField(max_length=64)
    event_type = models.CharField(max_length=128)
    payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    last_error = models.CharField(max_length=LAST_ERROR_MAX, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            # O relay só olha o que ainda falta publicar; o índice parcial fica pequeno.
            models.Index(
                fields=["available_at"],
                name="outbox_pending_idx",
                condition=models.Q(status__in=["PENDING", "FAILED"]),
            ),
            models.Index(fields=["aggregate_type", "aggregate_id"], name="outbox_aggregate_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.event_type} {self.id} [{self.status}]"

    def to_envelope(self) -> EventEnvelope:
        return EventEnvelope(
            event_id=str(self.id),
            event_type=self.event_type,
            aggregate_type=self.aggregate_type,
            aggregate_id=self.aggregate_id,
            payload=dict(self.payload),
            occurred_at=self.created_at.isoformat(),
        )


class ProcessedEvent(models.Model):
    """Marca que um handler já processou um evento (consumidor idempotente)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    event_id = models.UUIDField()
    handler = models.CharField(max_length=200)
    processed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["event_id", "handler"], name="processed_event_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.handler} <- {self.event_id}"
