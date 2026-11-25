"""Modo automático (seção 0 do HANDOFF): formulário -> protocolo -> WhatsApp -> e-mail."""

import re
import uuid
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from django.core import mail
from django.db import IntegrityError, transaction
from django.test import Client

from modules.accounts.models import Membership
from modules.audit.models import AuditLog
from modules.communications.models import Communication
from modules.consent import services as consent
from modules.consent.models import Channel, Purpose
from modules.crm import automation, protocol
from modules.crm.handlers import auto_forward_new_lead
from modules.crm.models import Lead, LeadActivity
from modules.legal_workflow.models import LegalCase
from modules.organizations.models import LawFirmContact, Organization
from shared.infrastructure.outbox.service import relay_pending

pytestmark = pytest.mark.django_db

FIRM_WHATSAPP = "5584999990000"
FIRM_EMAIL = "atendimento@escritorio.example.com"
DOCTOR = {"full_name": "Dra. Helena Martins", "phone": "(84) 98765-4321", "uf": "RN"}


@pytest.fixture
def site(make_org, settings):
    settings.OPERATION_MODE = "auto"
    settings.BRAND_NAME = "TetoMed"
    org = make_org("Operação")
    settings.PUBLIC_ORGANIZATION_ID = str(org.id)
    settings.LEAD_FORM_MIN_SECONDS = 0
    for purpose, channel in [
        (Purpose.LAW_FIRM_SHARING, Channel.NONE),
        (Purpose.EDUCATIONAL_CONTENT, Channel.EMAIL),
    ]:
        text = consent.create_text(org.id, purpose, channel, f"Texto {purpose}.", uuid.uuid4())
        consent.approve_text(text.id, org.id, uuid.uuid4())
    firm = Organization.objects.create(name="Escritório Parceiro", type=Organization.Type.LAW_FIRM)
    LawFirmContact.objects.create(
        operator=org,
        law_firm=firm,
        whatsapp_number=FIRM_WHATSAPP,
        notification_emails=[FIRM_EMAIL],
    )
    return org


def form(client: Client) -> dict[str, Any]:
    data: dict[str, Any] = client.get("/api/v1/leads/form/").json()
    return data


def send(client: Client, **over: Any) -> Any:
    f = form(client)
    body = {
        **DOCTOR,
        "accept_required": True,
        "shown_text_ids": [t["id"] for t in f["required_texts"]] + [f["educational"]["id"]],
        "attribution": {"utm_source": "instagram"},
        "form_token": f["form_token"],
        **over,
    }
    return client.post("/api/v1/leads/", body, content_type="application/json")


def deliver_events(capture: Any) -> None:
    with capture(execute=True):
        relay_pending()


# --- formulário e resposta ---------------------------------------------------------------


def test_form_asks_only_for_the_law_firm_authorization(site, client):
    f = form(client)
    assert f["available"] is True
    assert f["mode"] == "auto"
    assert len(f["required_texts"]) == 1
    assert f["whatsapp"] is None
    assert f["educational"] is not None


def test_form_is_unavailable_without_the_law_firm_contact(site, client):
    LawFirmContact.objects.all().delete()
    assert form(client)["available"] is False


def test_submission_returns_protocol_and_whatsapp_link_without_personal_data(site, client):
    res = send(client)
    assert res.status_code == 201
    data = res.json()
    assert re.fullmatch(r"TM-[23456789ABCDEFGHJKMNPQRSTUVWXYZ]{5}", data["protocol"])
    url = urlsplit(data["whatsapp_url"])
    assert (url.scheme, url.netloc, url.path) == ("https", "wa.me", f"/{FIRM_WHATSAPP}")
    text = parse_qs(url.query)["text"][0]
    assert text == (
        "Olá! Acabei de enviar meu pedido pelo site do TetoMed. "
        f"Meu protocolo é {data['protocol']}."
    )
    for personal in ("Helena", "Martins", "98765", "4321", "RN"):
        assert personal not in data["whatsapp_url"]
    lead = Lead.objects.get()
    assert lead.protocol == data["protocol"]
    assert lead.email == ""
    assert lead.income_sources == "?"


def test_whatsapp_and_consent_are_required(site, client):
    assert send(client, phone="").status_code == 400
    assert send(client, accept_required=False).status_code == 400
    assert send(client, educational=True).status_code == 400  # conteúdo educativo pede e-mail
    assert not Lead.objects.exists()


def test_same_whatsapp_keeps_the_same_protocol(site, client):
    first = send(client).json()["protocol"]
    again = send(client, full_name="Helena M.", phone="+55 84 98765-4321").json()["protocol"]
    assert first == again
    assert Lead.objects.count() == 1


def test_honeypot_looks_like_a_real_submission(site, client):
    res = send(client, website="http://spam.example")
    assert res.status_code == 201
    assert res.json()["protocol"].startswith("TM-")
    assert not Lead.objects.exists()


# --- encaminhamento automático ---------------------------------------------------------


def test_full_flow_forwards_and_emails_the_law_firm(
    site, client, django_capture_on_commit_callbacks
):
    send(client)
    deliver_events(django_capture_on_commit_callbacks)

    lead = Lead.objects.get()
    assert lead.stage == Lead.Stage.FORWARDED
    activity = LeadActivity.objects.get(lead=lead, kind=LeadActivity.Kind.STAGE_CHANGED)
    assert activity.actor_id is None
    assert activity.data["by"] == "system"
    assert AuditLog.objects.filter(action="lead.auto_forwarded", entity_id=str(lead.id)).exists()

    assert len(mail.outbox) == 1
    msg = mail.outbox[0]
    assert msg.to == [FIRM_EMAIL]
    assert str(lead.protocol) in str(msg.subject)
    for expected in (DOCTOR["full_name"], "+55 (84) 98765-4321", "UF: RN", "Origem: instagram"):
        assert expected in str(msg.body)
    # Nada é enviado ao médico e o escritório não ganha caso no sistema.
    assert not Communication.objects.exists()
    assert not LegalCase.objects.exists()


def test_without_authorization_nothing_goes_to_the_law_firm(site):
    lead = Lead.objects.create(
        organization_id=site.id, protocol="TM-ZZZZZ", full_name="Sem autorização", uf="SP"
    )
    envelope = type(
        "E", (), {"payload": {"organization_id": str(site.id)}, "aggregate_id": str(lead.id)}
    )()
    with transaction.atomic():
        auto_forward_new_lead(envelope)
    lead.refresh_from_db()
    assert lead.stage == Lead.Stage.NEW
    assert mail.outbox == []


def test_redelivered_event_does_not_forward_twice(site, client, django_capture_on_commit_callbacks):
    send(client)
    deliver_events(django_capture_on_commit_callbacks)
    lead = Lead.objects.get()
    assert automation.forward(site.id, lead.id) == automation.Forward.ALREADY
    assert LeadActivity.objects.filter(kind=LeadActivity.Kind.STAGE_CHANGED).count() == 1


# --- retorno do escritório ----------------------------------------------------------------


def test_one_click_outcome_from_the_email(site, client, django_capture_on_commit_callbacks):
    send(client)
    deliver_events(django_capture_on_commit_callbacks)
    hired = re.search(r"Contratou: \S+/retorno#(\S+)", str(mail.outbox[0].body))
    assert hired
    res = client.post(
        "/api/v1/leads/outcome/", {"token": hired.group(1)}, content_type="application/json"
    )
    assert res.status_code == 200
    assert res.json()["outcome"] == "hired"
    assert Lead.objects.get().stage == Lead.Stage.HIRED

    bad = client.post(
        "/api/v1/leads/outcome/", {"token": hired.group(1) + "x"}, content_type="application/json"
    )
    assert bad.status_code == 400


# --- painel no modo automático --------------------------------------------------------------


@pytest.fixture
def admin(site, make_member, client_for):
    m = make_member(site, Membership.Role.ADMIN, email="admin@example.com")
    return client_for(m)


def test_manual_routes_are_off(site, admin, client):
    send(client)
    lead = Lead.objects.get()
    me = admin.get("/api/v1/auth/me/").json()
    assert me["operation_mode"] == "auto"
    json = {"content_type": "application/json"}
    assert (
        admin.post(f"/api/v1/leads/{lead.id}/stage/", {"stage": "INTERESTED"}, **json).status_code
        == 404
    )
    assert admin.post(f"/api/v1/leads/{lead.id}/notes/", {"body": "x"}, **json).status_code == 404
    assert (
        admin.post(f"/api/v1/leads/{lead.id}/owner/", {"owner_id": None}, **json).status_code == 404
    )
    assert admin.post("/api/v1/assessments/", {"lead_id": str(lead.id)}, **json).status_code == 404
    assert admin.post("/api/v1/documents/upload/", {}, **json).status_code == 404
    assert admin.post("/api/v1/communications/", {}, **json).status_code == 404


def test_captured_list_and_csv_without_contact_data(site, admin, client, make_member, client_for):
    send(client)
    lead = Lead.objects.get()
    listing = admin.get("/api/v1/leads/captured/?days=7").json()
    assert listing["total"] == 1
    assert listing["results"][0]["protocol"] == lead.protocol
    # Encaminhado: o ADMIN pode chamar no WhatsApp; sem autorização de envio, não.
    digits = "55" + "".join(c for c in lead.phone if c.isdigit())
    expected = digits if lead.stage == Lead.Stage.FORWARDED else ""
    assert listing["results"][0]["whatsapp"] == expected
    Lead.objects.filter(pk=lead.pk).update(stage=Lead.Stage.NEW)
    assert admin.get("/api/v1/leads/captured/?days=7").json()["results"][0]["whatsapp"] == ""

    res = admin.get("/api/v1/leads/captured.csv")
    assert res.status_code == 200
    body = res.content.decode("utf-8-sig")
    assert lead.protocol in body
    for personal in ("Helena", "98765", "@"):
        assert personal not in body
    assert AuditLog.objects.filter(action="lead.export").exists()

    operator = client_for(make_member(site, Membership.Role.OPERATOR))
    assert operator.get("/api/v1/leads/captured.csv").status_code == 403


def test_admin_configures_the_law_firm(site, admin):
    res = admin.put(
        "/api/v1/organizations/law-firm/",
        {
            "name": "Novo Escritório",
            "whatsapp_number": "5511988887777",
            "notification_emails": ["a@b.com"],
        },
        content_type="application/json",
    )
    assert res.status_code == 200
    contact = LawFirmContact.objects.get(operator=site)
    assert contact.whatsapp_number == "5511988887777"
    bad = admin.put(
        "/api/v1/organizations/law-firm/",
        {"name": "X", "whatsapp_number": "(11) 9888", "notification_emails": ["a@b.com"]},
        content_type="application/json",
    )
    assert bad.status_code == 400


def test_weekly_summary_has_only_numbers(site, admin, client, django_capture_on_commit_callbacks):
    send(client)
    deliver_events(django_capture_on_commit_callbacks)
    mail.outbox.clear()
    assert automation.send_weekly_summary(site.id) is True
    msg = mail.outbox[0]
    assert msg.to == ["admin@example.com"]
    assert "Médicos captados: 1" in str(msg.body)
    assert "Encaminhados ao escritório: 1" in str(msg.body)
    assert "RN: 1" in str(msg.body)
    assert "Sem campanha aprovada: 1" in str(msg.body)
    assert "Helena" not in str(msg.body)
    assert str(Lead.objects.get().protocol) not in str(msg.body)


# --- protocolo ---------------------------------------------------------------------------


def test_protocol_format_and_collision_retry(settings):
    settings.PROTOCOL_PREFIX = "TM"
    code = protocol.new_code()
    assert re.fullmatch(r"TM-[23456789ABCDEFGHJKMNPQRSTUVWXYZ]{5}", code)
    assert not set("01ILO") & set(code[3:])

    taken = iter([True, True, False])
    assert protocol.unique_code(lambda _c: next(taken)).startswith("TM-")
    with pytest.raises(RuntimeError):
        protocol.unique_code(lambda _c: True)


def test_protocol_is_unique_in_the_database(site):
    Lead.objects.create(organization_id=site.id, protocol="TM-AAAAA", full_name="A", uf="SP")
    with pytest.raises(IntegrityError), transaction.atomic():
        Lead.objects.create(organization_id=site.id, protocol="TM-AAAAA", full_name="B", uf="SP")
