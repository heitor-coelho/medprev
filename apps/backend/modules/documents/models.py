"""Documentos enviados pelo médico (CNIS, contracheques, comprovantes).

O arquivo vai direto ao armazenamento por URL assinada; a chave do objeto não
contém dados pessoais. Só fica disponível depois do antivírus e da conferência
do tipo real do arquivo. Todo acesso fica no registro append-only.
"""

import uuid

from django.db import models
from django.utils import timezone

from shared.infrastructure.append_only import AppendOnlyModel, AppendOnlyQuerySet
from shared.infrastructure.crypto import EncryptedTextField
from shared.infrastructure.models import BaseModel

ALLOWED_TYPES = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}


class Document(BaseModel):
    class Kind(models.TextChoices):
        CNIS = "CNIS", "CNIS (vínculos, contribuições e remunerações)"
        PAYSLIP = "PAYSLIP", "Contracheque"
        CONTRIBUTION_PROOF = "CONTRIBUTION_PROOF", "Comprovante de contribuição"
        INCOME_REPORT = "INCOME_REPORT", "Informe de rendimentos"
        EMPLOYMENT_PROOF = "EMPLOYMENT_PROOF", "Documento de vínculo"
        OTHER = "OTHER", "Outro"

    class Status(models.TextChoices):
        PENDING_UPLOAD = "PENDING_UPLOAD", "Aguardando envio"
        UPLOADED = "UPLOADED", "Em verificação"
        CLEAN = "CLEAN", "Disponível"
        INFECTED = "INFECTED", "Bloqueado pelo antivírus"
        REJECTED = "REJECTED", "Recusado"

    class Channel(models.TextChoices):
        LINK = "LINK", "Link seguro do médico"
        PANEL = "PANEL", "Painel"

    organization_id = models.UUIDField(db_index=True)
    lead_id = models.UUIDField(db_index=True)
    kind = models.CharField(max_length=24, choices=Kind.choices)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING_UPLOAD)
    channel = models.CharField(max_length=8, choices=Channel.choices)
    # O nome original pode ter dados pessoais: fica cifrado e nunca vai para o armazenamento.
    original_name = EncryptedTextField()
    content_type = models.CharField(max_length=64)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64, blank=True)
    storage_key = models.CharField(max_length=200, unique=True)
    rejection_reason = models.CharField(max_length=200, blank=True)
    uploaded_by = models.UUIDField(null=True, blank=True)
    uploaded_at = models.DateTimeField(null=True, blank=True)
    scanned_at = models.DateTimeField(null=True, blank=True)
    retention_until = models.DateField()

    class Meta:
        indexes = [
            models.Index(fields=["lead_id", "-created_at"], name="document_lead_idx"),
            models.Index(
                fields=["status", "uploaded_at"],
                name="document_pending_scan_idx",
                condition=models.Q(status="UPLOADED"),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind} {self.id} [{self.status}]"

    @property
    def extension(self) -> str:
        return ALLOWED_TYPES.get(self.content_type, "bin")

    @property
    def download_name(self) -> str:
        """Nome do arquivo baixado: sem dados pessoais."""
        return f"{self.kind.lower()}-{str(self.id)[:8]}.{self.extension}"


class AccessQuerySet(AppendOnlyQuerySet["DocumentAccess"]):
    pass


class DocumentAccess(AppendOnlyModel):
    class Action(models.TextChoices):
        UPLOAD_URL_ISSUED = "UPLOAD_URL_ISSUED", "Endereço de envio gerado"
        UPLOADED = "UPLOADED", "Envio concluído"
        SCANNED = "SCANNED", "Verificado pelo antivírus"
        DOWNLOAD_URL_ISSUED = "DOWNLOAD_URL_ISSUED", "Link de download gerado"

    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="accesses")
    action = models.CharField(max_length=24, choices=Action.choices)
    actor_id = models.UUIDField(null=True, blank=True)
    via = models.CharField(max_length=8)
    ip = models.GenericIPAddressField(null=True, blank=True)
    detail = models.CharField(max_length=200, blank=True)
    occurred_at = models.DateTimeField(default=timezone.now)

    objects = AccessQuerySet.as_manager()

    class Meta:
        indexes = [models.Index(fields=["document", "-occurred_at"], name="document_access_idx")]

    def __str__(self) -> str:
        return f"{self.document_id} {self.action}"
