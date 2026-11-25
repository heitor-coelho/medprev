"""Operador fictício para ver o painel em desenvolvimento. Recusa rodar fora de DEBUG.

Imprime senha e segredo MFA (TOTP) na saída; a cada execução gera novos.
"""

import secrets
import uuid
from typing import Any

import pyotp
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from modules.accounts.models import Membership, User

DEMO_EMAIL = "operador.demo@tetomed.test"


class Command(BaseCommand):
    help = "Cria/renova o operador de demonstração (só com DEBUG)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--org-id", type=uuid.UUID, default=None)

    def handle(self, *args: Any, **opts: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("seed_demo_user só roda em desenvolvimento (DEBUG=true).")
        org_id = opts["org_id"] or uuid.UUID(str(settings.PUBLIC_ORGANIZATION_ID))
        password = secrets.token_urlsafe(14)
        user = User.objects.filter(email=DEMO_EMAIL).first()
        if user is None:
            user = User.objects.create_user(
                email=DEMO_EMAIL, password=password, name="Operador Demo"
            )
        else:
            user.set_password(password)
        user.mfa_secret = pyotp.random_base32()
        user.mfa_enabled_at = timezone.now()
        user.save()
        Membership.objects.get_or_create(
            user=user, organization_id=org_id, defaults={"role": Membership.Role.OPERATOR}
        )
        self.stdout.write(f"Operador demo: {DEMO_EMAIL}")
        self.stdout.write(f"Senha: {password}")
        self.stdout.write(f"Segredo MFA (TOTP): {user.mfa_secret}")
