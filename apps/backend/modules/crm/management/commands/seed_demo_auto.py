"""Captados fictícios do modo automático (só com DEBUG).

Cria médicos dos últimos 45 dias com protocolo, origem e situação (enviado ao
escritório, contratou, não seguiu), com o histórico que o sistema registraria.
Não cria autorizações nem campanhas aprovadas: essas dependem do advogado.
"""

import random
import uuid
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from modules.crm.models import Lead, LeadActivity, LeadAttribution
from modules.crm.protocol import unique_code
from shared.utilities.fingerprint import fingerprint

FIRST = [
    "Ana",
    "Bruno",
    "Carla",
    "Diego",
    "Elisa",
    "Fábio",
    "Gabriela",
    "Henrique",
    "Isabela",
    "João",
    "Karina",
    "Lucas",
    "Marina",
    "Nelson",
    "Olívia",
    "Pedro",
    "Raquel",
    "Sérgio",
    "Tatiana",
    "Vítor",
]
LAST = [
    "Almeida",
    "Barros",
    "Cardoso",
    "Duarte",
    "Esteves",
    "Farias",
    "Gomes",
    "Holanda",
    "Lacerda",
    "Medeiros",
    "Nogueira",
    "Pacheco",
    "Queiroz",
    "Ribeiro",
    "Siqueira",
    "Teixeira",
    "Vasconcelos",
]
UFS = (
    ["RN"] * 6 + ["PB"] * 4 + ["PE"] * 4 + ["CE"] * 3 + ["SP"] * 3 + ["BA", "RJ", "MG", "DF", "AL"]
)
SOURCES = ["instagram"] * 5 + ["google"] * 3 + ["facebook"] * 2 + [""] * 2
STAGES = ["FORWARDED"] * 11 + ["HIRED"] * 3 + ["CLOSED"] * 3 + ["NEW"] * 3


class Command(BaseCommand):
    help = "Cria captados fictícios do modo automático (só com DEBUG)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--org-id", type=uuid.UUID, default=None)
        parser.add_argument("--count", type=int, default=60)

    def handle(self, *args: Any, **opts: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("seed_demo_auto só roda em desenvolvimento (DEBUG=true).")
        org_id = opts["org_id"] or uuid.UUID(str(settings.PUBLIC_ORGANIZATION_ID))
        rnd = random.Random(2026)  # noqa: S311  # nosec B311 (dado fictício)
        now = timezone.now()
        created = 0
        for i in range(opts["count"]):
            phone = f"55849{80000000 + i:08d}"
            phone_fp = fingerprint("phone", phone)
            if Lead.objects.filter(organization_id=org_id, phone_fingerprint=phone_fp).exists():
                continue
            # Mais pedidos nos dias recentes (campanhas ganhando tração).
            days_ago = int(45 * rnd.random() ** 1.6)
            when = now - timedelta(
                days=days_ago, hours=rnd.randint(0, 14), minutes=rnd.randint(0, 59)
            )
            stage = rnd.choice(STAGES) if days_ago > 3 else rnd.choice(["FORWARDED"] * 4 + ["NEW"])
            title = rnd.choice(["Dr.", "Dra."])
            lead = Lead.objects.create(
                organization_id=org_id,
                protocol=unique_code(lambda c: Lead.objects.filter(protocol=c).exists()),
                full_name=f"{title} {rnd.choice(FIRST)} {rnd.choice(LAST)}",
                phone=phone,
                phone_fingerprint=phone_fp,
                uf=rnd.choice(UFS),
                stage=stage,
                last_submitted_at=when,
            )
            Lead.objects.filter(pk=lead.pk).update(created_at=when, updated_at=when)
            source = rnd.choice(SOURCES)
            LeadAttribution.objects.create(
                lead=lead,
                utm_source=source,
                utm_medium="social"
                if source in ("instagram", "facebook")
                else ("cpc" if source else ""),
                landing_path="/",
            )
            LeadActivity.objects.create(
                lead=lead, kind=LeadActivity.Kind.CREATED, data={"demo": True}, occurred_at=when
            )
            if stage != "NEW":
                LeadActivity.objects.create(
                    lead=lead,
                    kind=LeadActivity.Kind.STAGE_CHANGED,
                    data={"from": "NEW", "to": "FORWARDED", "by": "system", "demo": True},
                    occurred_at=when + timedelta(seconds=8),
                )
            if stage in ("HIRED", "CLOSED"):
                LeadActivity.objects.create(
                    lead=lead,
                    kind=LeadActivity.Kind.STAGE_CHANGED,
                    data={"from": "FORWARDED", "to": stage, "by": "law_firm_link", "demo": True},
                    occurred_at=min(now, when + timedelta(days=rnd.randint(1, 6))),
                )
            created += 1
        self.stdout.write(f"Captados fictícios criados: {created}")
