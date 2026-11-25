"""Cria os rascunhos (v1) dos textos de autorização do formulário do site.

Só cria o que ainda não existe. Os textos só passam a valer depois que um
advogado os aprova (POST /api/v1/consent-texts/<id>/approve/).
"""

import uuid
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from modules.consent.models import Channel, ConsentText, Purpose
from modules.consent.services import create_text

DRAFTS = [
    (
        Purpose.SERVICE_CONTACT,
        Channel.EMAIL,
        "Autorizo o uso do meu nome, e-mail e celular para que a equipe responda a esta "
        "solicitação de informações por e-mail.",
    ),
    (
        Purpose.LAW_FIRM_SHARING,
        Channel.NONE,
        "Autorizo o encaminhamento dos meus dados e documentos ao escritório de advocacia "
        "parceiro, exclusivamente para a análise da minha situação previdenciária.",
    ),
    (
        Purpose.SERVICE_CONTACT,
        Channel.WHATSAPP,
        "Aceito receber mensagens pelo WhatsApp sobre esta solicitação. É opcional, e posso "
        "cancelar quando quiser.",
    ),
    (
        Purpose.EDUCATIONAL_CONTENT,
        Channel.EMAIL,
        "Quero receber conteúdos educativos sobre contribuições ao INSS por e-mail. É opcional, "
        "e posso cancelar quando quiser.",
    ),
]


class Command(BaseCommand):
    help = "Cria rascunhos dos textos de autorização para aprovação do advogado."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--org-id", required=True, type=uuid.UUID)
        parser.add_argument("--created-by", type=uuid.UUID, default=uuid.UUID(int=0))

    def handle(self, *args: Any, **opts: Any) -> None:
        org_id: uuid.UUID = opts["org_id"]
        for purpose, channel, body in DRAFTS:
            if ConsentText.objects.filter(
                organization_id=org_id, purpose=purpose, channel=channel
            ).exists():
                self.stdout.write(f"já existe: {purpose}/{channel}")
                continue
            text = create_text(org_id, purpose, channel, body, opts["created_by"])
            self.stdout.write(f"rascunho criado: {purpose}/{channel} v{text.version} ({text.id})")
        self.stdout.write("Peça ao advogado para revisar e aprovar cada texto no painel.")
