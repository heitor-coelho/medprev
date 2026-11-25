import hashlib
import hmac
import json
import uuid
from typing import Any

import pytest
from django.core import mail
from django.db import transaction

from modules.accounts.models import Membership
from modules.audit.models import AuditLog
from modules.communications import services
from modules.communications.models import Communication, Notification
from modules.communications.senders import FakeWhatsApp
from modules.consent import services as consent
from modules.consent.models import Channel, Purpose, Source
from modules.crm import services as crm
from modules.crm.models import Lead
from shared.infrastructure.outbox.service import relay_pending
from shared.utilities.fingerprint import fingerprint

pytestmark = pytest.mark.django_db

PAIRS = [
    (Purpose.SERVICE_CONTACT, Channel.EMAIL),
    (Purpose.SERVICE_CONTACT, Channel.WHATSAPP),
    (Purpose.LAW_FIRM_SHARING, Channel.NONE),
    (Purpose.EDUCATIONAL_CONTENT, Channel.EMAIL),
]
SECRET = "segredo-do-app-de-teste"


@pytest.fixture(autouse=True)
def _reset(settings):
    FakeWhatsApp.sent.clear()
    FakeWhatsApp.fail_next = ""
    settings.WHATSAPP_APP_SECRET = SECRET
    settings.WHATSAPP_VERIFY_TOKEN = "token-de-verificacao"


@pytest.fixture
def org(make_org, settings):
    org = make_org("Operação")
    settings.PUBLIC_ORGANIZATION_ID = str(org.id)
    settings.LEAD_FORM_MIN_SECONDS = 0
    for purpose, channel in PAIRS:
        t = consent.create_text(
            org.id, purpose, channel, f"Texto aprovado {purpose}/{channel}.", uuid.uuid4()
        )
        consent.approve_text(t.id, org.id, uuid.uuid4())
    return org


def make_lead(org: Any, whatsapp: bool = True) -> Lead:
    email = f"{uuid.uuid4().hex[:6]}@example.com"
    lead = Lead.objects.create(
        organization_id=org.id,
        full_name="Helena Martins",
        email=email,
        email_fingerprint=fingerprint("email", email),
        phone="5584999991234",
        phone_fingerprint=fingerprint("phone", "5584999991234"),
        uf="RN",
    )
    pairs = [(Purpose.SERVICE_CONTACT, Channel.EMAIL)] + (
        [(Purpose.SERVICE_CONTACT, Channel.WHATSAPP)] if whatsapp else []
    )
    for purpose, channel in pairs:
        consent.grant(
            organization_id=org.id,
            subject_id=lead.id,
            purpose=purpose,
            channel=channel,
            source=Source.WEB_FORM,
        )
    return lead


def send(
    org: Any, lead: Lead, channel: str, capture: Any, template: str = "request_received"
) -> services.SendResult:
    with capture(execute=True):
        return services.request(org.id, lead.id, channel, template)


# --- portão de envio ---------------------------------------------------------------


def test_authorized_whatsapp_is_sent_and_points_to_the_consent(
    org, django_capture_on_commit_callbacks
):
    lead = make_lead(org)
    result = send(org, lead, "WHATSAPP", django_capture_on_commit_callbacks)
    assert result.status == "QUEUED"
    comm = Communication.objects.get()
    grant = consent.active_grant(lead.id, Purpose.SERVICE_CONTACT, Channel.WHATSAPP)
    assert grant is not None
    assert comm.consent_record_id == grant.id
    assert comm.status == Communication.Status.SENT
    to, template = FakeWhatsApp.sent[0]
    assert to == "5584999991234"
    assert template.params == ["Helena"]


def test_without_authorization_the_message_is_blocked(org, django_capture_on_commit_callbacks):
    lead = make_lead(org, whatsapp=False)
    result = send(org, lead, "WHATSAPP", django_capture_on_commit_callbacks)
    assert result.status == "BLOCKED"
    assert not Communication.objects.exists()
    assert FakeWhatsApp.sent == []
    assert AuditLog.objects.filter(action="communication.blocked", entity_id=str(lead.id)).exists()


def test_email_carries_the_preferences_link(org, django_capture_on_commit_callbacks):
    lead = make_lead(org)
    send(org, lead, "EMAIL", django_capture_on_commit_callbacks)
    assert len(mail.outbox) == 1
    assert "/autorizacoes#" in mail.outbox[0].body
    assert "Helena" in mail.outbox[0].body
    assert "R$" not in mail.outbox[0].body  # nenhuma promessa de valor


def test_revocation_before_sending_cancels(org):
    lead = make_lead(org)
    services.request(org.id, lead.id, "WHATSAPP", "request_received")  # sem executar o envio
    consent.revoke(
        organization_id=org.id,
        subject_id=lead.id,
        purpose=Purpose.SERVICE_CONTACT,
        channel=Channel.WHATSAPP,
        source=Source.SELF_SERVICE,
    )
    comm = services.deliver(Communication.objects.get().id)
    assert comm is not None
    assert comm.status == Communication.Status.CANCELLED
    assert FakeWhatsApp.sent == []


def test_temporary_failure_is_retried_and_permanent_one_warns_the_team(
    org, django_capture_on_commit_callbacks
):
    lead = make_lead(org)
    FakeWhatsApp.fail_next = "temporary"
    send(org, lead, "WHATSAPP", django_capture_on_commit_callbacks)
    comm = Communication.objects.get()
    assert comm.status == Communication.Status.FAILED
    assert comm.next_attempt_at is not None
    Communication.objects.filter(pk=comm.pk).update(next_attempt_at=comm.created_at)
    assert services.due_retries() == [comm.id]
    services.deliver(comm.id)
    comm.refresh_from_db()
    assert comm.status == Communication.Status.SENT

    FakeWhatsApp.fail_next = "permanent"
    send(org, lead, "WHATSAPP", django_capture_on_commit_callbacks)
    failed = Communication.objects.exclude(pk=comm.pk).get()
    assert failed.status == Communication.Status.FAILED
    assert failed.next_attempt_at is None
    assert Notification.objects.filter(kind="MESSAGE_FAILED", lead_id=lead.id).exists()


# --- confirmação automática do pedido (critério 11) --------------------------------


def submit_form(org: Any, whatsapp: bool) -> Lead:
    texts = [consent.current_text(org.id, p, c) for p, c in PAIRS]
    with transaction.atomic():
        return crm.submit(
            crm.Submission(
                full_name="Dra. Bianca Freitas",
                email=f"{uuid.uuid4().hex[:6]}@example.com",
                phone=f"(84) 9{uuid.uuid4().int % 10**8:08d}",
                uf="PB",
                income_sources="2",
                accept_required=True,
                whatsapp=whatsapp,
                shown_text_ids=[t.id for t in texts if t],
            )
        )


def test_new_request_is_confirmed_on_authorized_channels(org, django_capture_on_commit_callbacks):
    with_wa = submit_form(org, whatsapp=True)
    without_wa = submit_form(org, whatsapp=False)
    with django_capture_on_commit_callbacks(execute=True):
        relay_pending()
    sent = {(c.lead_id, c.channel) for c in Communication.objects.filter(status="SENT")}
    assert sent == {(with_wa.id, "EMAIL"), (with_wa.id, "WHATSAPP"), (without_wa.id, "EMAIL")}
    assert AuditLog.objects.filter(
        action="communication.blocked", entity_id=str(without_wa.id)
    ).exists()
    assert Notification.objects.filter(kind="NEW_LEAD").count() == 2


# --- webhook do WhatsApp ---------------------------------------------------------------


def post_webhook(client: Any, payload: dict[str, Any], secret: str = SECRET) -> Any:
    body = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(
        "/api/v1/webhooks/whatsapp/",
        body,
        content_type="application/json",
        HTTP_X_HUB_SIGNATURE_256=sig,
    )


def test_webhook_verification_and_signature(client):
    ok = client.get(
        "/api/v1/webhooks/whatsapp/",
        {
            "hub.mode": "subscribe",
            "hub.verify_token": "token-de-verificacao",
            "hub.challenge": "42",
        },
    )
    assert ok.status_code == 200
    assert ok.content == b"42"
    assert (
        client.get(
            "/api/v1/webhooks/whatsapp/", {"hub.mode": "subscribe", "hub.verify_token": "x"}
        ).status_code
        == 403
    )
    assert post_webhook(client, {"entry": []}, secret="outro-segredo").status_code == 403


def test_status_updates_never_go_backwards(org, client, django_capture_on_commit_callbacks):
    lead = make_lead(org)
    send(org, lead, "WHATSAPP", django_capture_on_commit_callbacks)
    comm = Communication.objects.get()

    def status(value: str) -> None:
        payload = {
            "entry": [
                {
                    "changes": [
                        {"value": {"statuses": [{"id": comm.provider_message_id, "status": value}]}}
                    ]
                }
            ]
        }
        assert post_webhook(client, payload).status_code == 200

    status("read")
    status("delivered")  # chegou atrasado: não regride
    comm.refresh_from_db()
    assert comm.status == Communication.Status.READ


def test_doctor_replying_sair_revokes_whatsapp(org, client):
    lead = make_lead(org)
    services.request(org.id, lead.id, "WHATSAPP", "request_received")  # fica na fila
    payload = {
        "entry": [
            {
                "changes": [
                    {"value": {"messages": [{"from": "5584999991234", "text": {"body": " sair "}}]}}
                ]
            }
        ]
    }
    assert post_webhook(client, payload).status_code == 200
    assert consent.active_grant(lead.id, Purpose.SERVICE_CONTACT, Channel.WHATSAPP) is None
    last = consent.latest_record(lead.id, Purpose.SERVICE_CONTACT, Channel.WHATSAPP)
    assert last is not None
    assert last.source == Source.CHANNEL_OPT_OUT
    assert Communication.objects.get().status == Communication.Status.CANCELLED
    assert Notification.objects.filter(kind="OPT_OUT", lead_id=lead.id).exists()


# --- API do painel ---------------------------------------------------------------------


def test_staff_sends_document_link_and_lawyer_cannot(
    org, make_member, client_for, django_capture_on_commit_callbacks
):
    lead = make_lead(org)
    consent.grant(
        organization_id=org.id,
        subject_id=lead.id,
        purpose=Purpose.LAW_FIRM_SHARING,
        channel=Channel.NONE,
        source=Source.WEB_FORM,
    )
    operator = client_for(make_member(org))
    lawyer = client_for(make_member(org, Membership.Role.LAWYER))
    body = {"lead_id": str(lead.id), "channel": "EMAIL", "template": "document_link"}
    with django_capture_on_commit_callbacks(execute=True):
        res = operator.post("/api/v1/communications/", body, content_type="application/json")
    assert res.status_code == 202
    assert "/enviar#" in mail.outbox[0].body
    assert (
        lawyer.post("/api/v1/communications/", body, content_type="application/json").status_code
        == 403
    )
    history = operator.get(f"/api/v1/communications/?lead_id={lead.id}").json()
    assert history[0]["template_label"] == "Link para enviar documentos"


def test_notifications_list_and_mark_read(org, make_member, client_for):
    operator = client_for(make_member(org))
    services.notify(org.id, Notification.Kind.NEW_LEAD, uuid.uuid4())
    data = operator.get("/api/v1/notifications/").json()
    assert data["unread"] == 1
    assert operator.post("/api/v1/notifications/read-all/").status_code == 204
    assert operator.get("/api/v1/notifications/").json()["unread"] == 0
