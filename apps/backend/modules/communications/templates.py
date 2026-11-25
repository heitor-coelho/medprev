"""Modelos de mensagem. Só esses podem ser enviados.

No WhatsApp, mensagens iniciadas pela empresa precisam de um modelo aprovado
pela Meta; o nome de cada um vem de WHATSAPP_TEMPLATES (settings). O texto do
e-mail fica aqui. Nenhum modelo promete valor ou resultado.
"""

from dataclasses import dataclass
from typing import Any

from django.conf import settings

from .senders import WhatsAppTemplate


@dataclass(frozen=True, slots=True)
class MessageTemplate:
    code: str
    label: str
    purpose: str
    subject: str
    body: str
    whatsapp_params: tuple[str, ...]


TEMPLATES: dict[str, MessageTemplate] = {
    "request_received": MessageTemplate(
        code="request_received",
        label="Confirmação do pedido",
        purpose="SERVICE_CONTACT",
        subject="{brand}: recebemos seu pedido de informações",
        body=(
            "Olá, {first_name}.\n\n"
            "Recebemos seu pedido de informações sobre as contribuições ao INSS acima do teto. "
            "Nossa equipe vai falar com você em breve pelo canal que você autorizou.\n\n"
            "Enquanto isso, você já pode baixar o seu CNIS no app Meu INSS "
            "(Extrato de Contribuições, opção “Vínculos, contribuições e remunerações”).\n\n"
            "Para ver ou cancelar suas autorizações: {preferences_url}\n\n"
            "Equipe {brand}"
        ),
        whatsapp_params=("first_name",),
    ),
    "document_link": MessageTemplate(
        code="document_link",
        label="Link para enviar documentos",
        purpose="SERVICE_CONTACT",
        subject="{brand}: envie seus documentos com segurança",
        body=(
            "Olá, {first_name}.\n\n"
            "Para seguir com a análise, envie seus documentos pelo link seguro abaixo. "
            "Ele vale por 7 dias e o arquivo vai direto para um armazenamento protegido:\n\n"
            "{upload_url}\n\n"
            "Por favor, não envie documentos por mensagem.\n\n"
            "Para ver ou cancelar suas autorizações: {preferences_url}\n\n"
            "Equipe {brand}"
        ),
        whatsapp_params=("first_name", "upload_url"),
    ),
}


def render_email(t: MessageTemplate, context: dict[str, Any]) -> tuple[str, str]:
    values = {"brand": settings.BRAND_NAME, **context}
    return t.subject.format(**values), t.body.format(**values)


def whatsapp_template(t: MessageTemplate, context: dict[str, Any]) -> WhatsAppTemplate:
    name, language = settings.WHATSAPP_TEMPLATES[t.code]
    return WhatsAppTemplate(
        name=name, language=language, params=[str(context[p]) for p in t.whatsapp_params]
    )
