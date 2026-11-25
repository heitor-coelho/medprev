"""Cloudflare Turnstile: prova de que quem envia o formulário é uma pessoa.

Sem `TURNSTILE_SECRET_KEY` (desenvolvimento e testes) a verificação é pulada.
Se a Cloudflare não responder, o envio passa: honeypot, token de tempo e limite
de taxa continuam valendo, e o médico não perde o pedido por falha de terceiro.
"""

import json
import logging
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings

logger = logging.getLogger(__name__)

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def enabled() -> bool:
    return bool(getattr(settings, "TURNSTILE_SECRET_KEY", ""))


def verify(token: str, remote_ip: str = "") -> bool:
    if not enabled():
        return True
    if not token:
        return False
    body = urlencode(
        {"secret": settings.TURNSTILE_SECRET_KEY, "response": token, "remoteip": remote_ip}
    ).encode()
    request = Request(VERIFY_URL, data=body, method="POST")
    try:
        # URL fixa da Cloudflare (https), nunca vinda do usuário.
        with urlopen(request, timeout=5) as response:  # noqa: S310  # nosec B310
            data = json.loads(response.read())
    except URLError, TimeoutError, ValueError:
        logger.warning("turnstile.unavailable")
        return True
    return bool(data.get("success"))
