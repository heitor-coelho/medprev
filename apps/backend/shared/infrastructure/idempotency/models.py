import uuid

from django.db import models
from django.utils import timezone

from shared.infrastructure.crypto import EncryptedTextField


class IdempotencyRecord(models.Model):
    """Resposta guardada para uma Idempotency-Key.

    `status_code` nulo = requisição ainda em andamento. O corpo da resposta
    pode ter dados pessoais (ex.: lead criado), por isso fica cifrado.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    scope = models.CharField(max_length=255)
    key = models.CharField(max_length=128)
    request_hash = models.CharField(max_length=64)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    response_body = EncryptedTextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["scope", "key"], name="idempotency_scope_key_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.scope} {self.key}"
