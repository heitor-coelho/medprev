"""Webhook do WhatsApp Cloud API.

GET: verificação da Meta (hub.verify_token). POST: só aceito com assinatura
X-Hub-Signature-256 válida (HMAC-SHA256 do corpo com o App Secret). Trata
status das mensagens e o pedido de saída do médico ("SAIR").
"""

import hashlib
import hmac
import json
import logging
from typing import Any

from django.conf import settings
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt

from modules.consent.public import Channel, ConsentError, Purpose, Source, active_grant, revoke
from modules.crm.public import leads_by_phone

from . import services
from .models import Communication, Notification

logger = logging.getLogger(__name__)

OPT_OUT_WORDS = {"SAIR", "PARAR", "STOP", "CANCELAR", "DESCADASTRAR"}


def valid_signature(body: bytes, header: str) -> bool:
    secret = settings.WHATSAPP_APP_SECRET
    if not secret or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


@transaction.atomic
def opt_out(phone: str) -> int:
    """Revoga o WhatsApp de todo lead com este celular e cancela mensagens na fila."""
    count = 0
    for org_id, lead_id in leads_by_phone(phone):
        if active_grant(lead_id, Purpose.SERVICE_CONTACT, Channel.WHATSAPP) is None:
            continue
        try:
            revoke(
                organization_id=org_id,
                subject_id=lead_id,
                purpose=Purpose.SERVICE_CONTACT,
                channel=Channel.WHATSAPP,
                source=Source.CHANNEL_OPT_OUT,
                reason="Pedido de saída pelo próprio WhatsApp.",
            )
        except ConsentError:
            continue
        Communication.objects.filter(
            lead_id=lead_id, channel="WHATSAPP", status=Communication.Status.QUEUED
        ).update(status=Communication.Status.CANCELLED)
        services.notify(org_id, Notification.Kind.OPT_OUT, lead_id)
        count += 1
    return count


def handle(payload: dict[str, Any]) -> None:
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for st in value.get("statuses", []):
                services.update_status(str(st.get("id", "")), str(st.get("status", "")))
            for msg in value.get("messages", []):
                text = str(msg.get("text", {}).get("body", "")).strip().upper()
                if text in OPT_OUT_WORDS:
                    opt_out(str(msg.get("from", "")))


@method_decorator(csrf_exempt, name="dispatch")
class WhatsAppWebhookView(View):
    def get(self, request: HttpRequest) -> HttpResponse:
        mode = request.GET.get("hub.mode")
        token = request.GET.get("hub.verify_token", "")
        expected = settings.WHATSAPP_VERIFY_TOKEN
        if mode == "subscribe" and expected and hmac.compare_digest(token, expected):
            return HttpResponse(request.GET.get("hub.challenge", ""), content_type="text/plain")
        return HttpResponse(status=403)

    def post(self, request: HttpRequest) -> HttpResponse:
        if not valid_signature(request.body, request.headers.get("X-Hub-Signature-256", "")):
            logger.warning("whatsapp.webhook_bad_signature")
            return HttpResponse(status=403)
        try:
            payload = json.loads(request.body)
        except ValueError:
            return HttpResponse(status=400)
        handle(payload)
        return HttpResponse(status=200)
