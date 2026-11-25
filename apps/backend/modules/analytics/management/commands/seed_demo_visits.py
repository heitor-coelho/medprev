"""Visitas fictícias (contagens diárias agregadas) para ver os indicadores. Só com DEBUG."""

import random
import uuid
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from modules.analytics.models import DailyVisit

SOURCES = {"instagram": 38, "google": 22, "facebook": 12, "direto": 9}


class Command(BaseCommand):
    help = "Cria visitas diárias fictícias dos últimos 45 dias (só com DEBUG)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--org-id", type=uuid.UUID, default=None)

    def handle(self, *args: Any, **opts: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("seed_demo_visits só roda em desenvolvimento (DEBUG=true).")
        org_id = opts["org_id"] or uuid.UUID(str(settings.PUBLIC_ORGANIZATION_ID))
        rnd = random.Random(7)  # noqa: S311  # nosec B311 (dado fictício)
        today = timezone.localdate()
        rows = 0
        for back in range(45):
            day = today - timedelta(days=back)
            growth = 0.45 + 0.55 * (45 - back) / 45
            for source, base in SOURCES.items():
                count = max(0, int(base * growth * rnd.uniform(0.6, 1.4)))
                DailyVisit.objects.update_or_create(
                    organization_id=org_id,
                    day=day,
                    path="/",
                    source=source,
                    campaign="",
                    defaults={"count": count},
                )
                rows += 1
        self.stdout.write(f"Dias x origens com visitas: {rows}")
