"""Campanhas de aquisição com aprovação jurídica obrigatória.

A aprovação vale para o conteúdo exato que o advogado viu: o hash dos campos
revisados fica gravado, e qualquer mudança nesses campos devolve a campanha
para rascunho.
"""

import hashlib
import json

from django.db import models

from shared.infrastructure.models import BaseModel

REVIEWED_FIELDS = (
    "name",
    "channel",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "landing_path",
    "content",
)


class Campaign(BaseModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Rascunho"
        PENDING_REVIEW = "PENDING_REVIEW", "Aguardando revisão jurídica"
        APPROVED = "APPROVED", "Aprovada"
        REJECTED = "REJECTED", "Recusada"
        ARCHIVED = "ARCHIVED", "Arquivada"

    class Channel(models.TextChoices):
        INSTAGRAM = "INSTAGRAM", "Instagram"
        FACEBOOK = "FACEBOOK", "Facebook"
        GOOGLE = "GOOGLE", "Google"
        LINKEDIN = "LINKEDIN", "LinkedIn"
        YOUTUBE = "YOUTUBE", "YouTube"
        EMAIL = "EMAIL", "E-mail para quem autorizou"
        EVENT = "EVENT", "Evento ou material impresso"
        OTHER = "OTHER", "Outro"

    organization_id = models.UUIDField(db_index=True)
    name = models.CharField(max_length=120)
    channel = models.CharField(max_length=16, choices=Channel.choices)
    utm_source = models.SlugField(max_length=60)
    utm_medium = models.SlugField(max_length=60)
    utm_campaign = models.SlugField(max_length=80)
    landing_path = models.CharField(max_length=200, default="/")
    # Texto do anúncio/post e descrição do criativo: é o que o advogado revisa.
    content = models.TextField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    created_by = models.UUIDField()
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.UUIDField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)
    approved_content_sha256 = models.CharField(max_length=64, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization_id", "utm_campaign"], name="campaign_utm_unique"
            ),
        ]
        indexes = [
            models.Index(fields=["organization_id", "status"], name="campaign_org_status_idx")
        ]

    def __str__(self) -> str:
        return f"{self.name} [{self.status}]"

    def content_sha256(self) -> str:
        data = {f: getattr(self, f) for f in REVIEWED_FIELDS}
        raw = json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()


class CampaignSpend(models.Model):
    """Investimento lançado pela equipe para uma campanha em um mês."""

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="spends")
    month = models.DateField(help_text="Primeiro dia do mês.")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_by = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "month"], name="campaign_spend_month_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.campaign_id} {self.month:%m/%Y}: {self.amount}"
