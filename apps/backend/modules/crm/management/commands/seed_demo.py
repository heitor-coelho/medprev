"""Leads fictícios para ver o painel em desenvolvimento. Recusa rodar fora de DEBUG.

Não cria autorizações: elas só nascem de textos aprovados por advogado e do
formulário do próprio médico. O usuário de demonstração é criado por
`seed_demo_user` (módulo accounts).
"""

import uuid
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from modules.crm.models import Lead, LeadActivity, LeadAttribution
from shared.utilities.fingerprint import fingerprint

LEADS = [
    ("Dra. Helena Martins", "RN", "3+", "NEW", "instagram"),
    ("Dr. Paulo Rezende", "PB", "2", "NEW", "google"),
    ("Dra. Bianca Freitas", "PE", "3+", "NEW", ""),
    ("Dr. Caio Albuquerque", "RN", "3+", "AWAITING_CONTACT", "instagram"),
    ("Dra. Lívia Torres", "PE", "2", "IN_SERVICE", "instagram"),
    ("Dr. Mateus Prado", "CE", "?", "IN_SERVICE", ""),
    ("Dra. Renata Lima", "SP", "2", "PREQUALIFIED", "google"),
    ("Dra. Helena Souza", "RN", "3+", "AWAITING_DOCUMENTS", "instagram"),
    ("Dr. Renato Campos", "BA", "2", "AWAITING_DOCUMENTS", "google"),
    ("Dr. Igor Batista", "SP", "3+", "DOCUMENTS_RECEIVED", "instagram"),
    ("Dra. Camila Rocha", "MG", "2", "FORWARDED", "google"),
    ("Dr. Felipe Nunes", "RJ", "3+", "CLOSED", ""),
]


class Command(BaseCommand):
    help = "Cria leads fictícios para desenvolvimento (só com DEBUG)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--org-id", type=uuid.UUID, default=None)

    def handle(self, *args: Any, **opts: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("seed_demo só roda em desenvolvimento (DEBUG=true).")
        org_id = opts["org_id"] or uuid.UUID(str(settings.PUBLIC_ORGANIZATION_ID))
        created = 0
        now = timezone.now()
        for i, (name, uf, income, stage, source) in enumerate(LEADS):
            email = f"demo{i}@exemplo.test"
            fp = fingerprint("email", email)
            if Lead.objects.filter(organization_id=org_id, email_fingerprint=fp).exists():
                continue
            lead = Lead.objects.create(
                organization_id=org_id,
                full_name=name,
                email=email,
                email_fingerprint=fp,
                phone=f"5584999{i:06d}",
                uf=uf,
                income_sources=income,
                stage=stage,
                last_submitted_at=now - timedelta(hours=i * 7 + 1),
            )
            LeadAttribution.objects.create(lead=lead, utm_source=source)
            LeadActivity.objects.create(
                lead=lead, kind=LeadActivity.Kind.CREATED, data={"demo": True}
            )
            created += 1
        self.stdout.write(f"Leads fictícios criados: {created}")
