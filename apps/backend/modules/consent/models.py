"""Consentimento por finalidade e canal (ADR-008).

- ConsentText: texto versionado. Só vale depois de aprovado por um advogado;
  aprovado, nunca muda (uma alteração é uma versão nova).
- ConsentRecord: append-only. Conceder e revogar são registros novos; o estado
  atual de (titular, finalidade, canal) é o registro mais recente.

O titular (`subject_id`) é o lead do módulo crm, referenciado sem FK entre módulos.
"""

import hashlib
import uuid
from typing import Any

from django.db import models
from django.utils import timezone

from shared.infrastructure.append_only import AppendOnlyModel, AppendOnlyQuerySet
from shared.infrastructure.models import BaseModel


class Purpose(models.TextChoices):
    SERVICE_CONTACT = "SERVICE_CONTACT", "Contato sobre a solicitação"
    LAW_FIRM_SHARING = "LAW_FIRM_SHARING", "Encaminhamento ao escritório parceiro"
    EDUCATIONAL_CONTENT = "EDUCATIONAL_CONTENT", "Conteúdos educativos"


class Channel(models.TextChoices):
    EMAIL = "EMAIL", "E-mail"
    WHATSAPP = "WHATSAPP", "WhatsApp"
    PHONE = "PHONE", "Telefone"
    NONE = "NONE", "Não se aplica"


class Source(models.TextChoices):
    WEB_FORM = "WEB_FORM", "Formulário do site"
    OPERATOR = "OPERATOR", "Registrado pela equipe"
    SELF_SERVICE = "SELF_SERVICE", "Página de autorizações do titular"
    CHANNEL_OPT_OUT = "CHANNEL_OPT_OUT", "Pedido de saída no próprio canal"


def sha256_text(body: str) -> str:
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


class ImmutableTextError(Exception):
    pass


class ConsentText(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Rascunho"
        APPROVED = "APPROVED", "Aprovado (em uso)"
        RETIRED = "RETIRED", "Substituído"

    organization_id = models.UUIDField(db_index=True)
    purpose = models.CharField(max_length=32, choices=Purpose.choices)
    channel = models.CharField(max_length=16, choices=Channel.choices)
    version = models.PositiveIntegerField()
    body = models.TextField()
    body_sha256 = models.CharField(max_length=64)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    created_by = models.UUIDField()
    approved_by = models.UUIDField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    retired_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization_id", "purpose", "channel", "version"],
                name="consent_text_version_unique",
            ),
            models.UniqueConstraint(
                fields=["organization_id", "purpose", "channel"],
                condition=models.Q(status="APPROVED"),
                name="consent_text_one_approved",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.purpose}/{self.channel} v{self.version} [{self.status}]"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            stored = ConsentText.objects.filter(pk=self.pk).values("body", "status").first()
            if stored and stored["status"] != self.Status.DRAFT and stored["body"] != self.body:
                raise ImmutableTextError("Texto aprovado não muda: crie uma nova versão.")
        self.body_sha256 = sha256_text(self.body)
        super().save(*args, **kwargs)


class ConsentRecord(AppendOnlyModel):
    class Action(models.TextChoices):
        GRANTED = "GRANTED", "Concedido"
        REVOKED = "REVOKED", "Revogado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    organization_id = models.UUIDField()
    subject_id = models.UUIDField()
    purpose = models.CharField(max_length=32, choices=Purpose.choices)
    channel = models.CharField(max_length=16, choices=Channel.choices)
    action = models.CharField(max_length=8, choices=Action.choices)
    # Texto aceito (concessão). Na revogação aponta o texto que estava em vigor.
    text = models.ForeignKey(ConsentText, on_delete=models.PROTECT, related_name="records")
    source = models.CharField(max_length=20, choices=Source.choices)
    # Prova do ato: IP, navegador, hash do texto, versão do formulário, observação da equipe.
    evidence = models.JSONField(default=dict, blank=True)
    actor_id = models.UUIDField(null=True, blank=True)
    occurred_at = models.DateTimeField(default=timezone.now)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        indexes = [
            models.Index(
                fields=["subject_id", "purpose", "channel", "-occurred_at"],
                name="consent_subject_state_idx",
            ),
            models.Index(fields=["organization_id", "-occurred_at"], name="consent_org_at_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.subject_id} {self.purpose}/{self.channel} {self.action}"
