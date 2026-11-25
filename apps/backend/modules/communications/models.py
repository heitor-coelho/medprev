"""Mensagens enviadas aos médicos e notificações internas da equipe.

Toda mensagem aponta para o registro de consentimento que a autorizou
(ADR-008); sem consentimento em vigor, nada é criado nem enviado (o bloqueio
vai para a auditoria). O conteúdo não é guardado: só o modelo usado.
"""

import uuid

from django.db import models
from django.utils import timezone

from shared.infrastructure.crypto import EncryptedTextField
from shared.infrastructure.models import BaseModel


class Communication(BaseModel):
    class Channel(models.TextChoices):
        EMAIL = "EMAIL", "E-mail"
        WHATSAPP = "WHATSAPP", "WhatsApp"

    class Status(models.TextChoices):
        QUEUED = "QUEUED", "Na fila"
        SENT = "SENT", "Enviada"
        DELIVERED = "DELIVERED", "Entregue"
        READ = "READ", "Lida"
        FAILED = "FAILED", "Falhou"
        CANCELLED = "CANCELLED", "Cancelada (autorização revogada)"

    organization_id = models.UUIDField(db_index=True)
    lead_id = models.UUIDField(db_index=True)
    channel = models.CharField(max_length=10, choices=Channel.choices)
    purpose = models.CharField(max_length=32)
    template = models.CharField(max_length=40)
    # Registro de consentimento que autorizou (obrigatório).
    consent_record_id = models.UUIDField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    provider_message_id = models.CharField(max_length=128, blank=True, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True)
    requested_by = models.UUIDField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    # Dados extras do modelo (ex.: link de envio de documentos), cifrados.
    payload = EncryptedTextField(blank=True)

    class Meta:
        indexes = [models.Index(fields=["lead_id", "-created_at"], name="communication_lead_idx")]

    def __str__(self) -> str:
        return f"{self.channel} {self.template} [{self.status}]"


class Notification(models.Model):
    """Aviso interno para a equipe (sem dados pessoais no texto)."""

    class Kind(models.TextChoices):
        NEW_LEAD = "NEW_LEAD", "Novo pedido de informações"
        DOCUMENT_RECEIVED = "DOCUMENT_RECEIVED", "Documento recebido"
        CASE_CONCLUDED = "CASE_CONCLUDED", "Análise concluída pelo escritório"
        MESSAGE_FAILED = "MESSAGE_FAILED", "Mensagem não entregue"
        OPT_OUT = "OPT_OUT", "Médico cancelou o WhatsApp"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    organization_id = models.UUIDField(db_index=True)
    # Nulo = toda a equipe de atendimento; preenchido = só aquela pessoa.
    user_id = models.UUIDField(null=True, blank=True)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    lead_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [
            models.Index(fields=["organization_id", "-created_at"], name="notification_org_idx")
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.lead_id}"


class NotificationRead(models.Model):
    """Quem já leu: uma notificação para a equipe é lida por pessoa."""

    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="reads")
    user_id = models.UUIDField()
    read_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["notification", "user_id"], name="notification_read_unique"
            )
        ]

    def __str__(self) -> str:
        return f"{self.notification_id} lida por {self.user_id}"
