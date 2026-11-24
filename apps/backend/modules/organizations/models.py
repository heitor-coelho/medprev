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
