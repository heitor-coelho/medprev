"""Contagem de visitas ao site, só agregada.

Sem cookie, sem IP e sem identificador de visitante: cada linha é um contador
por dia, página, origem e campanha. Não dá para reconstruir quem visitou.
"""

from django.db import models


class DailyVisit(models.Model):
    organization_id = models.UUIDField()
    day = models.DateField()
    path = models.CharField(max_length=120)
    source = models.CharField(max_length=100)
    campaign = models.CharField(max_length=100, blank=True)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization_id", "day", "path", "source", "campaign"],
                name="daily_visit_unique",
            )
        ]
        indexes = [models.Index(fields=["organization_id", "day"], name="daily_visit_org_day_idx")]

    def __str__(self) -> str:
        return f"{self.day} {self.path} {self.source}: {self.count}"
