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
        "Autorizo o TetoMed a usar meu nome, e-mail e celular para responder a esta solicitação "
        "de informações por e-mail. Posso revogar esta autorização a qualquer momento pelos "
        "canais da Política de Privacidade.",
    ),
    (
        Purpose.LAW_FIRM_SHARING,
        Channel.NONE,
        # Rascunho com base na LGPD (arts. 7º, I, 8º, 9º e 18). Modelo atual: um consultor (não
        # advogado) atende pelo WhatsApp e leva o caso a advogados parceiros. Preencha o
        # responsável pelos dados antes de aprovar.
        "Autorizo [NOME OU RAZÃO SOCIAL, CPF/CNPJ] (TetoMed) a usar meu nome, meu WhatsApp, meu "
        "e-mail (se eu informar), meu estado e o protocolo deste pedido para que um consultor do "
        "TetoMed fale comigo pelo WhatsApp sobre minhas contribuições ao INSS, e a compartilhar "
        "esses dados e os documentos que eu enviar com advogados parceiros, apenas para que "
        "avaliem o meu caso. O consultor não é advogado. Meus dados não serão usados para outro "
        "fim nem repassados a mais ninguém, e posso pedir a qualquer momento o nome dos advogados "
        "que os receberam. Posso revogar esta autorização quando quiser, sem custo, pelos canais "
        "da Política de Privacidade (Lei 13.709/2018, arts. 7º, I, 8º, 9º e 18).",
    ),
    (
        Purpose.SERVICE_CONTACT,
        Channel.WHATSAPP,
        "Opcional: aceito receber mensagens do TetoMed pelo WhatsApp sobre esta solicitação. "
        "Posso cancelar quando quiser respondendo SAIR.",
    ),
    (
        Purpose.EDUCATIONAL_CONTENT,
        Channel.EMAIL,
        "Opcional: quero receber por e-mail conteúdos educativos do TetoMed sobre contribuições "
        "ao INSS. Meu e-mail não será usado para outra finalidade nem compartilhado, e posso "
        "cancelar quando quiser pelo link presente em cada mensagem.",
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
