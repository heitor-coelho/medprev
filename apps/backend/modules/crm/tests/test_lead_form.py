import uuid
from typing import Any

import pytest
from django.db import connection
from django.test import Client, override_settings

from modules.acquisition import services as campaigns
from modules.audit.models import AuditLog
from modules.consent import services as consent
from modules.consent.models import Channel, ConsentRecord, Purpose
from modules.crm.models import Lead
from shared.infrastructure.outbox.models import OutboxEvent

pytestmark = pytest.mark.django_db

PAIRS = [
    (Purpose.SERVICE_CONTACT, Channel.EMAIL),
    (Purpose.LAW_FIRM_SHARING, Channel.NONE),
    (Purpose.SERVICE_CONTACT, Channel.WHATSAPP),
    (Purpose.EDUCATIONAL_CONTENT, Channel.EMAIL),
]


@pytest.fixture
def site(make_org, settings):
    org = make_org("Operação")
    settings.PUBLIC_ORGANIZATION_ID = str(org.id)
    settings.LEAD_FORM_MIN_SECONDS = 0
    for purpose, channel in PAIRS:
        text = consent.create_text(
            org.id, purpose, channel, f"Texto aprovado de {purpose}/{channel}.", uuid.uuid4()
        )
        consent.approve_text(text.id, org.id, uuid.uuid4())
    return org


def form(client: Client) -> dict[str, Any]:
    data: dict[str, Any] = client.get("/api/v1/leads/form/").json()
    return data


def payload(f: dict[str, Any], **over: Any) -> dict[str, Any]:
    shown = [t["id"] for t in f["required_texts"]] + [f["whatsapp"]["id"], f["educational"]["id"]]
    base = {
        "full_name": "Dra. Helena Martins",
        "email": "Helena.Martins@Example.com",
        "phone": "(84) 99999-1234",
        "uf": "RN",
        "income_sources": "3+",
        "accept_required": True,
        "whatsapp": True,
        "educational": False,
        "shown_text_ids": shown,
        "attribution": {
            "utm_source": "instagram",
            "utm_campaign": "cnis-nov-2026",
            "referrer": "https://l.instagram.com/?u=https%3A%2F%2Ftetomed.com.br&e=AT0",
            "landing_path": "/",
        },
        "form_token": f["form_token"],
        "website": "",
    }
    return {**base, **over}


def post(client: Client, body: dict[str, Any], key: str | None = None) -> Any:
    headers: dict[str, Any] = {"HTTP_IDEMPOTENCY_KEY": key} if key else {}
    return client.post("/api/v1/leads/", body, content_type="application/json", **headers)


# --- definição do formulário ----------------------------------------------------------


def test_form_is_unavailable_without_approved_texts(make_org, settings, client):
    settings.PUBLIC_ORGANIZATION_ID = str(make_org().id)
    assert form(client)["available"] is False


def test_form_shows_the_approved_texts(site, client):
    f = form(client)
    assert f["available"] is True
    assert len(f["required_texts"]) == 2
    assert f["whatsapp"]["body"].startswith("Texto aprovado")
    assert f["form_token"]


# --- envio -------------------------------------------------------------------------------


def test_submission_creates_lead_consents_and_attribution(site, client):
    campaign = campaigns.create(
        site.id,
        uuid.uuid4(),
        {
            "name": "Carrossel",
            "channel": "INSTAGRAM",
            "utm_source": "instagram",
            "utm_medium": "carrossel",
            "utm_campaign": "cnis-nov-2026",
            "landing_path": "/",
            "content": "Texto da campanha revisado.",
        },
    )
    campaigns.submit(campaign.id, site.id, campaign.created_by)
    campaigns.review(campaign.id, site.id, uuid.uuid4(), approve=True, notes="")

    res = post(client, payload(form(client)))
    assert res.status_code == 201
    assert res.json() == {"status": "received", "protocol": None, "whatsapp_url": None}

    lead = Lead.objects.get()
    assert lead.email == "helena.martins@example.com"
    assert lead.phone == "5584999991234"
    assert lead.attribution.campaign_id == campaign.id
    assert lead.attribution.referrer_host == "l.instagram.com"

    granted = {(r.purpose, r.channel) for r in ConsentRecord.objects.filter(subject_id=lead.id)}
    assert granted == {
        (Purpose.SERVICE_CONTACT, Channel.EMAIL),
        (Purpose.LAW_FIRM_SHARING, Channel.NONE),
        (Purpose.SERVICE_CONTACT, Channel.WHATSAPP),
    }
    rec = ConsentRecord.objects.filter(subject_id=lead.id).first()
    assert rec is not None
    assert rec.evidence["form_version"] == "landing-v3"
    assert "ip" in rec.evidence

    event = OutboxEvent.objects.get(event_type="crm.lead_created")
    assert "helena" not in str(event.payload).lower()
    assert AuditLog.objects.filter(action="lead.created").exists()


def test_email_and_phone_are_encrypted_at_rest(site, client):
    post(client, payload(form(client)))
    with connection.cursor() as cur:
        cur.execute("SELECT email, phone, email_fingerprint FROM crm_lead")
        email, phone, fp = cur.fetchone()
    assert "helena" not in email.lower()
    assert "99999" not in phone
    assert len(fp) == 64


def test_required_authorization_is_mandatory(site, client):
    res = post(client, payload(form(client), accept_required=False))
    assert res.status_code == 400
    assert not Lead.objects.exists()


def test_whatsapp_needs_a_phone(site, client):
    res = post(client, payload(form(client), phone=""))
    assert res.status_code == 400
    assert "celular" in res.json()["detail"]


def test_outdated_text_asks_to_reload(site, client):
    f = form(client)
    newer = consent.create_text(
        site.id,
        Purpose.SERVICE_CONTACT,
        Channel.WHATSAPP,
        "Nova redação aprovada do WhatsApp.",
        uuid.uuid4(),
    )
    consent.approve_text(newer.id, site.id, uuid.uuid4())
    res = post(client, payload(f))
    assert res.status_code == 409
    assert not Lead.objects.exists()


def test_resubmission_reuses_the_lead_without_revealing_it(site, client):
    first = post(client, payload(form(client)))
    second = post(
        client, payload(form(client), email="  HELENA.martins@example.com ", educational=True)
    )
    assert first.json() == second.json()
    lead = Lead.objects.get()
    assert lead.submissions == 2
    assert ConsentRecord.objects.filter(
        subject_id=lead.id, purpose=Purpose.EDUCATIONAL_CONTENT
    ).exists()
    assert OutboxEvent.objects.filter(event_type="crm.lead_resubmitted").count() == 1


def test_unapproved_campaign_is_recorded_but_not_linked(site, client):
    post(client, payload(form(client)))
    attribution = Lead.objects.get().attribution
    assert attribution.utm_campaign == "cnis-nov-2026"
    assert attribution.campaign_id is None
    assert attribution.unapproved_campaign is True


# --- anti-spam -----------------------------------------------------------------------


def test_honeypot_pretends_success_and_saves_nothing(site, client):
    res = post(client, payload(form(client), website="http://spam.example"))
    assert res.status_code == 201
    assert not Lead.objects.exists()


def test_too_fast_submission_is_rejected(site, client):
    with override_settings(LEAD_FORM_MIN_SECONDS=60):
        res = post(client, payload(form(client)))
    assert res.status_code == 400
    assert not Lead.objects.exists()


def test_forged_token_is_rejected(site, client):
    res = post(client, payload(form(client), form_token="token-inventado"))
    assert res.status_code == 400


def test_same_idempotency_key_does_not_create_twice(site, client):
    key = str(uuid.uuid4())
    body = payload(form(client))
    assert post(client, body, key).status_code == 201
    assert post(client, body, key).status_code == 201
    assert Lead.objects.get().submissions == 1
