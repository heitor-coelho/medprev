"""Leads: médicos que pediram informações pelo formulário do site.

Lead só nasce de formulário preenchido pelo próprio médico (nunca de dados de
mercado). E-mail e telefone ficam cifrados; a impressão digital (HMAC) serve
para encontrar envios repetidos sem guardar o dado em claro.
"""

import uuid

from django.db import models
from django.utils import timezone

from shared.infrastructure.append_only import AppendOnlyModel, AppendOnlyQuerySet
from shared.infrastructure.crypto import EncryptedTextField
from shared.infrastructure.models import BaseModel


class Lead(BaseModel):
    class Stage(models.TextChoices):
        NEW = "NEW", "Novo interessado"
        INTERESTED = "INTERESTED", "Manifestou interesse"
        AWAITING_CONTACT = "AWAITING_CONTACT", "Aguardando contato solicitado"
        IN_SERVICE = "IN_SERVICE", "Em atendimento administrativo"
        PREQUALIFIED = "PREQUALIFIED", "Pré-qualificação concluída"
        AWAITING_DOCUMENTS = "AWAITING_DOCUMENTS", "Aguardando documentação"
        DOCUMENTS_RECEIVED = "DOCUMENTS_RECEIVED", "Documentação recebida"
        FORWARDED = "FORWARDED", "Encaminhado ao escritório"
        IN_LEGAL_REVIEW = "IN_LEGAL_REVIEW", "Em análise jurídica"
        REVIEW_DONE = "REVIEW_DONE", "Análise concluída"
        HIRED = "HIRED", "Contratação formalizada"
        NOT_VIABLE = "NOT_VIABLE", "Sem viabilidade identificada"
        CLOSED = "CLOSED", "Encerrado"

    class IncomeSources(models.TextChoices):
        ONE = "1", "Uma"
        TWO = "2", "Duas"
        THREE_PLUS = "3+", "Três ou mais"
        UNKNOWN = "?", "Não sabe"

    organization_id = models.UUIDField(db_index=True)
    full_name = models.CharField(max_length=150)
    # Código que o médico informa ao escritório no WhatsApp (prova de origem).
    protocol = models.CharField(max_length=16, unique=True, null=True)  # noqa: DJ001
    email = EncryptedTextField(blank=True)
    email_fingerprint = models.CharField(max_length=64, blank=True)
    phone = EncryptedTextField(blank=True)
    phone_fingerprint = models.CharField(max_length=64, blank=True)
    uf = models.CharField(max_length=2)
    income_sources = models.CharField(
        max_length=2, choices=IncomeSources.choices, default=IncomeSources.UNKNOWN
    )
    stage = models.CharField(max_length=24, choices=Stage.choices, default=Stage.NEW)
    owner_id = models.UUIDField(null=True, blank=True)
    submissions = models.PositiveIntegerField(default=1)
    last_submitted_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization_id", "email_fingerprint"],
                condition=~models.Q(email_fingerprint=""),
                name="lead_email_unique",
            ),
            models.UniqueConstraint(
                fields=["organization_id", "phone_fingerprint"],
                condition=~models.Q(phone_fingerprint=""),
                name="lead_phone_unique",
            ),
        ]
        indexes = [models.Index(fields=["organization_id", "stage"], name="lead_org_stage_idx")]

    def __str__(self) -> str:
        return f"Lead {self.id} [{self.stage}]"


class LeadAttribution(BaseModel):
    """Origem do primeiro contato. Campanha só é ligada se aprovada por advogado."""

    lead = models.OneToOneField(Lead, on_delete=models.CASCADE, related_name="attribution")
    utm_source = models.CharField(max_length=100, blank=True)
    utm_medium = models.CharField(max_length=100, blank=True)
    utm_campaign = models.CharField(max_length=100, blank=True)
    utm_term = models.CharField(max_length=100, blank=True)
    utm_content = models.CharField(max_length=100, blank=True)
    campaign_id = models.UUIDField(null=True, blank=True)
    # utm_campaign informado mas sem campanha aprovada: fica registrado para auditoria.
    unapproved_campaign = models.BooleanField(default=False)
    referrer_host = models.CharField(max_length=255, blank=True)
    landing_path = models.CharField(max_length=200, blank=True)

    def __str__(self) -> str:
        return f"{self.utm_source}/{self.utm_campaign}"


class LeadActivityQuerySet(AppendOnlyQuerySet["LeadActivity"]):
    pass


class LeadActivity(AppendOnlyModel):
    """Histórico do atendimento (append-only). Notas ficam cifradas."""

    class Kind(models.TextChoices):
        CREATED = "CREATED", "Pedido recebido pelo site"
        RESUBMITTED = "RESUBMITTED", "Novo envio do formulário"
        STAGE_CHANGED = "STAGE_CHANGED", "Mudança de etapa"
        OWNER_CHANGED = "OWNER_CHANGED", "Mudança de responsável"
        NOTE = "NOTE", "Nota"
        DOCUMENT_RECEIVED = "DOCUMENT_RECEIVED", "Documento recebido"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    lead = models.ForeignKey(Lead, on_delete=models.PROTECT, related_name="activities")
    kind = models.CharField(max_length=24, choices=Kind.choices)
    actor_id = models.UUIDField(null=True, blank=True)
    # Dados estruturados sem PII: etapas de/para, ids de responsável.
    data = models.JSONField(default=dict, blank=True)
    note = EncryptedTextField(blank=True)
    occurred_at = models.DateTimeField(default=timezone.now)

    objects = LeadActivityQuerySet.as_manager()

    class Meta:
        indexes = [models.Index(fields=["lead", "-occurred_at"], name="lead_activity_idx")]

    def __str__(self) -> str:
        return f"{self.lead_id} {self.kind}"
