from django.db import models
from django.db.models import Q

from shared.infrastructure.models import BaseModel


class Organization(BaseModel):
    class Type(models.TextChoices):
        OPERATOR = "OPERATOR", "Operação tecnológica"
        LAW_FIRM = "LAW_FIRM", "Escritório de advocacia"
        CLINIC = "CLINIC", "Clínica"
        HOSPITAL = "HOSPITAL", "Hospital"
        ASSOCIATION = "ASSOCIATION", "Associação ou entidade"
        ACCOUNTING = "ACCOUNTING", "Contabilidade"

    name = models.CharField(max_length=200)
    type = models.CharField(max_length=20, choices=Type.choices)
    # NULL (não "") para a unicidade valer só quando há CNPJ.
    cnpj = models.CharField(max_length=14, null=True, blank=True)  # noqa: DJ001
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["cnpj"], condition=Q(cnpj__isnull=False), name="uniq_org_cnpj"
            ),
            models.CheckConstraint(
                condition=Q(cnpj__isnull=True) | Q(cnpj__regex=r"^\d{14}$"),
                name="org_cnpj_digits",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class LawFirmContact(models.Model):
    """Para onde o modo automático leva o médico e manda o aviso de lead novo.

    Fica no escritório (organização LAW_FIRM) ligado à operação que capta.
    """

    operator = models.OneToOneField(
        Organization, on_delete=models.CASCADE, related_name="law_firm_contact"
    )
    law_firm = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="+")
    # E.164 só com dígitos (ex.: 5584999999999).
    whatsapp_number = models.CharField(max_length=15)
    notification_emails = models.JSONField(default=list)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(whatsapp_number__regex=r"^[1-9]\d{9,14}$"),
                name="law_firm_whatsapp_e164",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.law_firm} ({self.operator})"
