"""Cria a primeira organização e o primeiro ADMIN.

O administrador recebe por e-mail o link para definir a senha e, no primeiro
login, configura o MFA. Nenhuma senha passa pela linha de comando.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from modules.accounts.models import Membership, User
from modules.accounts.services import send_password_link
from modules.audit.public import record
from modules.organizations.public import OrganizationType, create_organization


class Command(BaseCommand):
    help = "Cria organização + administrador inicial e envia o link de definição de senha."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--org-name", required=True)
        parser.add_argument(
            "--org-type", default=OrganizationType.OPERATOR, choices=OrganizationType.values
        )
        parser.add_argument("--email", required=True)
        parser.add_argument("--name", required=True)

    @transaction.atomic
    def handle(self, *args: Any, **opts: Any) -> None:
        if User.objects.filter(email__iexact=opts["email"]).exists():
            raise CommandError("Já existe usuário com este e-mail.")
        org = create_organization(name=opts["org_name"], type=opts["org_type"])
        user = User.objects.create_user(email=opts["email"], name=opts["name"])
        membership = Membership.objects.create(
            user=user, organization_id=org.id, role=Membership.Role.ADMIN
        )
        record(
            "membership.created",
            organization_id=org.id,
            entity_type="membership",
            entity_id=membership.id,
            metadata={"role": "ADMIN", "source": "bootstrap_admin"},
        )
        send_password_link(user, purpose="invite")
        self.stdout.write(
            self.style.SUCCESS(f"Organização {org.id} criada. Link enviado ao admin.")
        )
