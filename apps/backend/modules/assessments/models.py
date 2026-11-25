"""Questionário preliminar do atendimento.

Organiza as respostas do médico para o escritório. NÃO emite parecer, não
calcula valores e não diz se há direito: isso é decisão do advogado.
Append-only: corrigir uma resposta grava uma nova versão; vale a mais recente.
"""

import uuid

from django.db import models
from django.utils import timezone

from shared.infrastructure.append_only import AppendOnlyModel, AppendOnlyQuerySet

QUESTIONNAIRE_VERSION = "2026-11"


class Answer(models.TextChoices):
    YES = "YES", "Sim"
    NO = "NO", "Não"
    UNSURE = "UNSURE", "Não sabe"


class Period(models.TextChoices):
    LAST_5_YEARS = "LAST_5_YEARS", "Últimos 5 anos"
    CUSTOM = "CUSTOM", "Período específico"


class AssessmentQuerySet(AppendOnlyQuerySet["Assessment"]):
    pass


class Assessment(AppendOnlyModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid7, editable=False)
    organization_id = models.UUIDField()
    lead_id = models.UUIDField()
    version = models.PositiveIntegerField()
    questionnaire_version = models.CharField(max_length=16, default=QUESTIONNAIRE_VERSION)

    multiple_jobs = models.CharField(max_length=8, choices=Answer.choices)
    different_establishments = models.CharField(max_length=8, choices=Answer.choices)
    individual_contributor = models.CharField(max_length=8, choices=Answer.choices)
    period = models.CharField(max_length=16, choices=Period.choices)
    period_from_year = models.PositiveSmallIntegerField(null=True, blank=True)
    period_to_year = models.PositiveSmallIntegerField(null=True, blank=True)
    has_cnis_access = models.CharField(max_length=8, choices=Answer.choices)
    wants_law_firm_review = models.BooleanField()

    filled_by = models.UUIDField()
    created_at = models.DateTimeField(default=timezone.now)

    objects = AssessmentQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["lead_id", "version"], name="assessment_version_unique"
            ),
        ]
        indexes = [models.Index(fields=["lead_id", "-version"], name="assessment_lead_idx")]

    def __str__(self) -> str:
        return f"Questionário {self.lead_id} v{self.version}"
