"""Portas de envio: e-mail (Django MAILERS) e WhatsApp (Cloud API oficial da Meta).

WHATSAPP_SENDER escolhe a implementação: a oficial em produção, a falsa em
desenvolvimento e testes (registra em memória e no log, não envia nada).
"""

import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, ClassVar, Protocol

from django.conf import settings
from django.core.mail import send_mail
from django.utils.module_loading import import_string

logger = logging.getLogger(__name__)


class SendError(Exception):
    """Falha que vale tentar de novo (rede, provedor fora do ar, limite)."""


class PermanentSendError(Exception):
    """Falha que não adianta repetir (número inválido, modelo inexistente)."""


@dataclass(frozen=True, slots=True)
class WhatsAppTemplate:
    name: str
    language: str = "pt_BR"
    params: list[str] = field(default_factory=list)


class WhatsAppSender(Protocol):
    def send_template(self, to: str, template: WhatsAppTemplate) -> str: ...


class CloudApiWhatsApp:
    """POST /{phone-number-id}/messages com um modelo aprovado pela Meta."""

    def send_template(self, to: str, template: WhatsAppTemplate) -> str:
        url = (
            f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/"
            f"{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
        )
        body: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "template",
            "template": {
                "name": template.name,
                "language": {"code": template.language},
                "components": [
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": p} for p in template.params],
                    }
                ],
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode(),
            method="POST",
            headers={
                "Authorization": f"Bearer {settings.WHATSAPP_TOKEN}",
                "Content-Type": "application/json",
            },
        )
        try:
            # URL fixa e https da API da Meta (montada acima), nunca vinda do usuário.
            with urllib.request.urlopen(req, timeout=15) as res:  # noqa: S310  # nosec B310
                data = json.loads(res.read())
        except urllib.error.HTTPError as exc:
            if exc.code in (400, 404):
                raise PermanentSendError(f"WhatsApp recusou ({exc.code}).") from exc
            raise SendError(f"WhatsApp indisponível ({exc.code}).") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise SendError("Sem conexão com o WhatsApp.") from exc
        return str(data["messages"][0]["id"])


class FakeWhatsApp:
    """Desenvolvimento e testes: não envia; guarda o que teria sido enviado."""

    sent: ClassVar[list[tuple[str, WhatsAppTemplate]]] = []
    fail_next: ClassVar[str] = ""  # "", "temporary" ou "permanent"

    def send_template(self, to: str, template: WhatsAppTemplate) -> str:
        if FakeWhatsApp.fail_next == "temporary":
            FakeWhatsApp.fail_next = ""
            raise SendError("Falha simulada.")
        if FakeWhatsApp.fail_next == "permanent":
            FakeWhatsApp.fail_next = ""
            raise PermanentSendError("Número inválido (simulado).")
        FakeWhatsApp.sent.append((to, template))
        logger.info("whatsapp.fake_sent", extra={"template": template.name})
        return f"wamid.fake.{len(FakeWhatsApp.sent)}"


@lru_cache(maxsize=1)
def _whatsapp(path: str) -> WhatsAppSender:
    sender: WhatsAppSender = import_string(path)()
    return sender


def get_whatsapp() -> WhatsAppSender:
    return _whatsapp(settings.WHATSAPP_SENDER)


def send_email(to: str, subject: str, body: str) -> None:
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[to],
        )
    except OSError as exc:
        raise SendError("Servidor de e-mail indisponível.") from exc
