"""Casos encaminhados ao escritório e as decisões (humanas) dos advogados.

O caso é aberto automaticamente quando o lead chega a "Encaminhado ao escritório".
Cada ato do advogado (iniciar análise, pedir documentos, concluir) vira um
registro append-only com a justificativa cifrada.
"""

import uuid

from django.db import models
from django.utils import timezone

from shared.infrastructure.append_only import AppendOnlyModel, AppendOnlyQuerySet
from shared.infrastructure.crypto import EncryptedTextField
from shared.infrastructure.models import BaseModel


class LegalCase(BaseModel):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Aguardando análise"
        IN_REVIEW = "IN_REVIEW", "Em análise"
        AWAITING_DOCUMENTS = "AWAITING_DOCUMENTS", "Aguardando documentos"
        CONCLUDED = "CONCLUDED", "Análise concluída"

    class Outcome(models.TextChoices):
        VIABLE = "VIABLE", "Há fundamento para seguir"
        NOT_VIABLE = "NOT_VIABLE", "Sem viabilidade identificada"

    organization_id = models.UUIDField(db_index=True)
    lead_id = models.UUIDField(unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    outcome = models.CharField(max_length=12, choices=Outcome.choices, blank=True)
    hired = models.BooleanField(default=False)
    lawyer_id = models.UUIDField(null=True, blank=True)
    opened_at = models.DateTimeField(default=timezone.now)

    def __str__(self) -> str:
        return f"Caso {self.lead_id} [{self.status}]"


class DecisionQuerySet(AppendOnlyQuerySet["LegalDecision"]):
    pass


class LegalDecision(AppendOnlyModel):
    class Kind(models.TextChoices):
        OPENED = "OPENED", "Caso recebido"
        REVIEW_STARTED = "REVIEW_STARTED", "Análise iniciada"
        DOCUMENTS_REQUESTED = "DOCUMENTS_REQUESTED", "Documentos solicitados"
        CONCLUDED = "CONCLUDED", "Análise concluída"
        HIRED = "HIRED", "Contratação formalizada"
        DOCUMENTS_RECEIVED = "DOCUMENTS_RECEIVED", "Documento recebido"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    case = models.ForeignKey(LegalCase, on_delete=models.PROTECT, related_name="decisions")
    kind = models.CharField(max_length=24, choices=Kind.choices)
    lawyer_id = models.UUIDField(null=True, blank=True)
    outcome = models.CharField(max_length=12, blank=True)
    documents = models.JSONField(default=list, blank=True)
    reasoning = EncryptedTextField(blank=True)
    occurred_at = models.DateTimeField(default=timezone.now)

    objects = DecisionQuerySet.as_manager()

    class Meta:
        indexes = [models.Index(fields=["case", "-occurred_at"], name="legal_decision_idx")]

    def __str__(self) -> str:
        return f"{self.case_id} {self.kind}"
