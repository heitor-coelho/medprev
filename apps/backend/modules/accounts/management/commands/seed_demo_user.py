"""Usuário fictício para ver o painel em desenvolvimento. Recusa rodar fora de DEBUG.

Imprime senha e segredo MFA (TOTP) na saída; a cada execução gera novos.
`--role ADMIN` cria o administrador demo (telas Captados e Escritório parceiro).
"""

import secrets
import uuid
from typing import Any

import pyotp
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from modules.accounts.models import Membership, User

DEMO = {
    Membership.Role.OPERATOR: ("operador.demo@tetomed.test", "Operador Demo", "Operador demo"),
    Membership.Role.ADMIN: ("admin.demo@tetomed.test", "Admin Demo", "Admin demo"),
}


class Command(BaseCommand):
    help = "Cria/renova o usuário de demonstração (só com DEBUG)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--org-id", type=uuid.UUID, default=None)
        parser.add_argument(
            "--role", choices=[str(r) for r in DEMO], default=Membership.Role.OPERATOR
        )

    def handle(self, *args: Any, **opts: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("seed_demo_user só roda em desenvolvimento (DEBUG=true).")
        org_id = opts["org_id"] or uuid.UUID(str(settings.PUBLIC_ORGANIZATION_ID))
        role = Membership.Role(opts["role"])
        email, name, label = DEMO[role]
        password = secrets.token_urlsafe(14)
        user = User.objects.filter(email=email).first()
        if user is None:
            user = User.objects.create_user(email=email, password=password, name=name)
        else:
            user.set_password(password)
        user.mfa_secret = pyotp.random_base32()
        user.mfa_enabled_at = timezone.now()
        user.save()
        Membership.objects.get_or_create(user=user, organization_id=org_id, defaults={"role": role})
        self.stdout.write(f"{label}: {email}")
        self.stdout.write(f"Senha: {password}")
        self.stdout.write(f"Segredo MFA (TOTP): {user.mfa_secret}")
