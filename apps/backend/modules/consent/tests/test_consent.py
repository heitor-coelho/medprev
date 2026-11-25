import uuid
from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction

from modules.accounts.models import Membership
from modules.audit.models import AuditLog
from modules.consent import services
from modules.consent.models import (
    Channel,
    ConsentRecord,
    ConsentText,
    ImmutableTextError,
    Purpose,
    Source,
)
from modules.crm.models import Lead
from shared.infrastructure.append_only import AppendOnlyError
from shared.infrastructure.outbox.models import OutboxEvent

pytestmark = pytest.mark.django_db

BODY = "Aceito receber mensagens pelo WhatsApp sobre esta solicitação."
WA: dict[str, Any] = {"purpose": Purpose.SERVICE_CONTACT, "channel": Channel.WHATSAPP}


@pytest.fixture
def org(make_org):
    return make_org()


@pytest.fixture
def approved_wa(org):
    text = services.create_text(org.id, **WA, body=BODY, actor_id=uuid.uuid4())
    return services.approve_text(text.id, org.id, uuid.uuid4())


def grant(org: Any, subject: uuid.UUID, **kw: Any) -> ConsentRecord:
    params = {"source": Source.WEB_FORM, "evidence": {"ip": "203.0.113.7"}, **WA, **kw}
    return services.grant(organization_id=org.id, subject_id=subject, **params)


# --- textos ------------------------------------------------------------------


def test_grant_requires_a_lawyer_approved_text(org):
    services.create_text(org.id, **WA, body=BODY, actor_id=uuid.uuid4())  # só rascunho
    with pytest.raises(services.ConsentError, match="aprovado"):
        grant(org, uuid.uuid4())


def test_new_version_retires_the_previous_one(org, approved_wa):
    v2 = services.create_text(org.id, **WA, body=BODY + " Versão revisada.", actor_id=uuid.uuid4())
    assert v2.version == 2
    services.approve_text(v2.id, org.id, uuid.uuid4())
    approved_wa.refresh_from_db()
    assert approved_wa.status == ConsentText.Status.RETIRED
    current = services.current_text(org.id, **WA)
    assert current is not None
    assert current.id == v2.id


def test_approved_text_cannot_change(approved_wa):
    approved_wa.body = "Outro texto qualquer, alterado depois da aprovação."
    with pytest.raises(ImmutableTextError):
        approved_wa.save()


@pytest.mark.parametrize(
    ("purpose", "channel"),
    [(Purpose.LAW_FIRM_SHARING, Channel.WHATSAPP), (Purpose.SERVICE_CONTACT, Channel.NONE)],
)
def test_invalid_purpose_channel_pairs(org, purpose, channel):
    with pytest.raises(services.ConsentError):
        services.create_text(org.id, purpose, channel, BODY, uuid.uuid4())


# --- concessão e revogação -------------------------------------------------------


def test_grant_stores_text_version_and_evidence(org, approved_wa):
    subject = uuid.uuid4()
    rec = grant(org, subject)
    assert rec.action == ConsentRecord.Action.GRANTED
    assert rec.text_id == approved_wa.id
    assert rec.evidence["text_sha256"] == approved_wa.body_sha256
    assert rec.evidence["ip"] == "203.0.113.7"
    assert services.active_grant(subject, **WA) == rec


def test_repeating_the_same_grant_does_not_duplicate(org, approved_wa):
    subject = uuid.uuid4()
    assert grant(org, subject).id == grant(org, subject).id
    assert ConsentRecord.objects.filter(subject_id=subject).count() == 1


def test_revoke_appends_and_blocks(org, approved_wa):
    subject = uuid.uuid4()
    granted = grant(org, subject)
    revoked = services.revoke(
        organization_id=org.id,
        subject_id=subject,
        source=Source.SELF_SERVICE,
        reason="não quero",
        **WA,
    )
    assert revoked.action == ConsentRecord.Action.REVOKED
    assert services.active_grant(subject, **WA) is None
    # nada foi apagado: a concessão continua no histórico
    assert list(ConsentRecord.objects.filter(subject_id=subject).order_by("occurred_at")) == [
        granted,
        revoked,
    ]
    again = services.revoke(
        organization_id=org.id, subject_id=subject, source=Source.SELF_SERVICE, **WA
    )
    assert again.id == revoked.id


def test_revoke_without_grant_fails(org, approved_wa):
    with pytest.raises(services.ConsentError):
        services.revoke(
            organization_id=org.id, subject_id=uuid.uuid4(), source=Source.OPERATOR, **WA
        )


def test_grant_and_revoke_emit_events_and_audit_without_personal_data(org, approved_wa):
    subject = uuid.uuid4()
    grant(org, subject)
    services.revoke(organization_id=org.id, subject_id=subject, source=Source.OPERATOR, **WA)
    types = list(
        OutboxEvent.objects.filter(aggregate_id=str(subject)).values_list("event_type", flat=True)
    )
    assert types == ["consent.granted", "consent.revoked"]
    for ev in OutboxEvent.objects.filter(aggregate_id=str(subject)):
        assert "ip" not in ev.payload
    assert AuditLog.objects.filter(action__in=["consent.granted", "consent.revoked"]).count() == 2


def test_records_are_append_only(org, approved_wa):
    rec = grant(org, uuid.uuid4())
    with pytest.raises(AppendOnlyError):
        rec.save()
    with pytest.raises(AppendOnlyError):
        rec.delete()
    with pytest.raises(AppendOnlyError):
        ConsentRecord.objects.all().update(action="REVOKED")


def test_database_blocks_changes_on_postgresql(org, approved_wa):
    if connection.vendor != "postgresql":
        pytest.skip("trigger só existe em PostgreSQL")
    grant(org, uuid.uuid4())
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cur:
        cur.execute("UPDATE consent_consentrecord SET action = 'REVOKED'")


# --- API --------------------------------------------------------------------------


def test_only_admin_creates_and_only_lawyer_approves_texts(make_org, make_member, client_for):
    org = make_org()
    admin = client_for(make_member(org, Membership.Role.ADMIN))
    operator = client_for(make_member(org))
    lawyer = client_for(make_member(org, Membership.Role.LAWYER))
    payload = {"purpose": "SERVICE_CONTACT", "channel": "WHATSAPP", "body": BODY}

    assert operator.post("/api/v1/consent-texts/", payload).status_code == 403
    created = admin.post("/api/v1/consent-texts/", payload)
    assert created.status_code == 201
    text_id = created.json()["id"]

    assert admin.post(f"/api/v1/consent-texts/{text_id}/approve/").status_code == 403
    approved = lawyer.post(f"/api/v1/consent-texts/{text_id}/approve/")
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"


def test_admin_approves_only_when_enabled(make_org, make_member, client_for, settings):
    org = make_org()
    member = make_member(org, Membership.Role.ADMIN)
    admin = client_for(member)
    payload = {"purpose": "SERVICE_CONTACT", "channel": "WHATSAPP", "body": BODY}
    text_id = admin.post("/api/v1/consent-texts/", payload).json()["id"]
    assert admin.get("/api/v1/auth/me/").json()["consent_admin_can_approve"] is False
    settings.CONSENT_ADMIN_CAN_APPROVE = True
    assert admin.get("/api/v1/auth/me/").json()["consent_admin_can_approve"] is True
    approved = admin.post(f"/api/v1/consent-texts/{text_id}/approve/")
    assert approved.status_code == 200
    assert ConsentText.objects.get(pk=text_id).approved_by == member.user_id


def test_operator_registers_and_revokes_consent(make_org, make_member, client_for):
    org = make_org()
    text = services.create_text(org.id, **WA, body=BODY, actor_id=uuid.uuid4())
    services.approve_text(text.id, org.id, uuid.uuid4())
    operator = client_for(make_member(org))
    unknown = operator.post(
        "/api/v1/consents/",
        {
            "subject_id": str(uuid.uuid4()),
            **WA,
            "evidence_note": "Pediu por e-mail em 12/11 às 10h.",
        },
    )
    assert unknown.status_code == 400  # só lead existente da organização
    lead = Lead.objects.create(
        organization_id=org.id,
        full_name="Dra. Teste",
        email="t@example.com",
        email_fingerprint="x",
        uf="RN",
    )
    subject = str(lead.id)

    short = operator.post(
        "/api/v1/consents/", {"subject_id": subject, **WA, "evidence_note": "curta"}
    )
    assert short.status_code == 400  # exige registrar como a autorização foi obtida

    created = operator.post(
        "/api/v1/consents/",
        {"subject_id": subject, **WA, "evidence_note": "Pediu por e-mail em 12/11 às 10h."},
    )
    assert created.status_code == 201
    rec_id = created.json()["id"]
    assert created.json()["source"] == "OPERATOR"

    revoked = operator.post(f"/api/v1/consents/{rec_id}/revoke/", {"reason": "pediu por telefone"})
    assert revoked.status_code == 200
    history = operator.get(f"/api/v1/consents/?subject_id={subject}").json()
    assert [r["action"] for r in history] == ["REVOKED", "GRANTED"]


def test_records_are_isolated_by_organization(make_org, make_member, client_for):
    a, b = make_org("A"), make_org("B")
    text = services.create_text(a.id, **WA, body=BODY, actor_id=uuid.uuid4())
    services.approve_text(text.id, a.id, uuid.uuid4())
    rec = grant(a, uuid.uuid4())
    other = client_for(make_member(b, Membership.Role.ADMIN))
    assert other.get(f"/api/v1/consents/{rec.id}/").status_code == 404
    assert other.post(f"/api/v1/consents/{rec.id}/revoke/").status_code == 404


def test_subject_manages_own_consents_with_signed_link(client, org, approved_wa):
    subject = uuid.uuid4()
    grant(org, subject)
    token = services.make_preferences_token(org.id, subject)
    url = f"/api/v1/consents/preferences/{token}/"

    state = client.get(url).json()
    assert state[0]["granted"] is True

    after = client.post(url, WA, content_type="application/json")
    assert after.status_code == 200
    assert after.json()[0]["granted"] is False
    last = services.latest_record(subject, **WA)
    assert last is not None
    assert last.source == Source.SELF_SERVICE

    assert client.get("/api/v1/consents/preferences/token-falso/").status_code == 404


def test_revocation_wins_even_if_the_clock_goes_back(org, approved_wa, monkeypatch):
    """Relógio da máquina voltando (NTP, VM) não pode fazer a revogação "sumir"."""
    from datetime import timedelta

    subject = uuid.uuid4()
    granted = grant(org, subject)
    past = granted.occurred_at - timedelta(seconds=30)
    monkeypatch.setattr("modules.consent.services.timezone.now", lambda: past)
    revoked = services.revoke(
        organization_id=org.id, subject_id=subject, source=Source.SELF_SERVICE, **WA
    )
    assert revoked.occurred_at > granted.occurred_at
    assert services.active_grant(subject, **WA) is None
    assert [s.granted for s in services.current_state(subject)] == [False]
