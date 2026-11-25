import uuid
from typing import Any

import pytest
from django.db import connection

from modules.accounts.models import Membership
from modules.assessments import services as assessments
from modules.audit.models import AuditLog
from modules.consent import services as consent
from modules.consent.models import Channel, Purpose, Source
from modules.crm import pipeline
from modules.crm.models import Lead, LeadActivity, LeadAttribution
from shared.infrastructure.append_only import AppendOnlyError
from shared.infrastructure.outbox.models import OutboxEvent
from shared.utilities.fingerprint import fingerprint

pytestmark = pytest.mark.django_db
Stage = Lead.Stage


# --- regras puras -------------------------------------------------------------


@pytest.mark.parametrize(
    ("current", "target", "role", "ok"),
    [
        (Stage.NEW, Stage.IN_SERVICE, "OPERATOR", True),
        (Stage.IN_SERVICE, Stage.NEW, "OPERATOR", True),
        (Stage.DOCUMENTS_RECEIVED, Stage.FORWARDED, "OPERATOR", True),
        (Stage.FORWARDED, Stage.IN_LEGAL_REVIEW, "OPERATOR", False),
        (Stage.FORWARDED, Stage.IN_SERVICE, "OPERATOR", False),
        (Stage.FORWARDED, Stage.IN_SERVICE, "ADMIN", True),
        (Stage.FORWARDED, Stage.IN_LEGAL_REVIEW, "LAWYER", True),
        (Stage.IN_LEGAL_REVIEW, Stage.NOT_VIABLE, "LAWYER", True),
        (Stage.IN_LEGAL_REVIEW, Stage.IN_SERVICE, "LAWYER", False),
        (Stage.IN_SERVICE, Stage.IN_LEGAL_REVIEW, "LAWYER", False),
        (Stage.REVIEW_DONE, Stage.CLOSED, "OPERATOR", True),
        (Stage.CLOSED, Stage.IN_SERVICE, "OPERATOR", False),
        (Stage.CLOSED, Stage.IN_SERVICE, "ADMIN", True),
        (Stage.CLOSED, Stage.HIRED, "ADMIN", False),
        (Stage.NEW, Stage.IN_SERVICE, "ANALYST", False),
    ],
)
def test_transition_rules(current, target, role, ok):
    if ok:
        pipeline.check(current, target, role)
    else:
        with pytest.raises(pipeline.TransitionError):
            pipeline.check(current, target, role)


# --- cenário com API ----------------------------------------------------------


@pytest.fixture
def org(make_org):
    org = make_org("Operação")
    for purpose, channel in [
        (Purpose.LAW_FIRM_SHARING, Channel.NONE),
        (Purpose.SERVICE_CONTACT, Channel.WHATSAPP),
    ]:
        text = consent.create_text(
            org.id, purpose, channel, f"Texto aprovado {purpose}.", uuid.uuid4()
        )
        consent.approve_text(text.id, org.id, uuid.uuid4())
    return org


@pytest.fixture
def people(org, make_member, client_for):
    admin = make_member(org, Membership.Role.ADMIN)
    operator = make_member(org)
    lawyer = make_member(org, Membership.Role.LAWYER)
    analyst = make_member(org, Membership.Role.ANALYST)
    return {
        "admin": client_for(admin),
        "operator": client_for(operator),
        "lawyer": client_for(lawyer),
        "analyst": client_for(analyst),
        "operator_id": operator.user_id,
        "lawyer_id": lawyer.user_id,
    }


def make_lead(
    org: Any, stage: str = Stage.NEW, sharing: bool = True, name: str = "Dra. Ana"
) -> Lead:
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    lead = Lead.objects.create(
        organization_id=org.id,
        full_name=name,
        email=email,
        email_fingerprint=fingerprint("email", email),
        uf="RN",
        stage=stage,
    )
    LeadAttribution.objects.create(lead=lead, utm_source="instagram")
    if sharing:
        consent.grant(
            organization_id=org.id,
            subject_id=lead.id,
            purpose=Purpose.LAW_FIRM_SHARING,
            channel=Channel.NONE,
            source=Source.WEB_FORM,
        )
    return lead


ANSWERS = {
    "multiple_jobs": "YES",
    "different_establishments": "YES",
    "individual_contributor": "NO",
    "period": "LAST_5_YEARS",
    "has_cnis_access": "YES",
    "wants_law_firm_review": True,
}


def answer(org: Any, lead: Lead, **over: Any) -> None:
    assessments.submit(org.id, lead.id, uuid.uuid4(), {**ANSWERS, **over})


def move(client: Any, lead: Lead, stage: str, note: str = "") -> Any:
    return client.post(
        f"/api/v1/leads/{lead.id}/stage/",
        {"stage": stage, "note": note},
        content_type="application/json",
    )


def board_ids(client: Any, **params: str) -> set[str]:
    res = client.get("/api/v1/leads/board/", params)
    assert res.status_code == 200
    return {lead["id"] for col in res.json() for lead in col["leads"]}


def test_staff_sees_all_stages_and_analyst_has_no_access(org, people):
    lead = make_lead(org)
    columns = people["operator"].get("/api/v1/leads/board/").json()
    assert [c["stage"] for c in columns] == pipeline.ORDER
    assert str(lead.id) in board_ids(people["operator"])
    assert people["analyst"].get("/api/v1/leads/board/").status_code == 403


def test_lawyer_only_sees_forwarded_leads_with_sharing_authorized(org, people):
    new = make_lead(org)
    forwarded = make_lead(org, Stage.FORWARDED)
    revoked = make_lead(org, Stage.FORWARDED)
    consent.revoke(
        organization_id=org.id,
        subject_id=revoked.id,
        purpose=Purpose.LAW_FIRM_SHARING,
        channel=Channel.NONE,
        source=Source.SELF_SERVICE,
    )
    visible = board_ids(people["lawyer"])
    assert visible == {str(forwarded.id)}
    assert people["lawyer"].get(f"/api/v1/leads/{new.id}/").status_code == 404
    assert people["lawyer"].get(f"/api/v1/leads/{revoked.id}/").status_code == 404


def test_forwarding_requires_sharing_authorization(org, people):
    without = make_lead(org, Stage.DOCUMENTS_RECEIVED, sharing=False)
    res = move(people["operator"], without, Stage.FORWARDED)
    assert res.status_code == 409
    assert "autorizou" in res.json()["detail"]

    ok = make_lead(org, Stage.DOCUMENTS_RECEIVED)
    answer(org, ok)
    res = move(people["operator"], ok, Stage.FORWARDED)
    assert res.status_code == 200
    assert res.json()["stage"] == Stage.FORWARDED
    act = LeadActivity.objects.get(lead=ok, kind=LeadActivity.Kind.STAGE_CHANGED)
    assert act.data == {"from": Stage.DOCUMENTS_RECEIVED, "to": Stage.FORWARDED}
    assert OutboxEvent.objects.filter(
        event_type="crm.lead_stage_changed", aggregate_id=str(ok.id)
    ).exists()
    assert AuditLog.objects.filter(action="lead.stage_changed", entity_id=str(ok.id)).exists()


def test_legal_stages_belong_to_the_lawyer(org, people):
    lead = make_lead(org, Stage.FORWARDED)
    assert move(people["operator"], lead, Stage.IN_LEGAL_REVIEW).status_code == 409
    assert move(people["lawyer"], lead, Stage.IN_LEGAL_REVIEW).status_code == 200
    assert move(people["lawyer"], lead, Stage.NOT_VIABLE).status_code == 409  # sem motivo
    res = move(people["lawyer"], lead, Stage.NOT_VIABLE, "Contribuições dentro do teto no período.")
    assert res.status_code == 200


def test_closing_needs_a_reason_and_only_admin_reopens(org, people):
    lead = make_lead(org, Stage.IN_SERVICE)
    assert move(people["operator"], lead, Stage.CLOSED).status_code == 409
    assert move(people["operator"], lead, Stage.CLOSED, "Médico desistiu.").status_code == 200
    assert move(people["operator"], lead, Stage.IN_SERVICE).status_code == 409
    assert move(people["admin"], lead, Stage.IN_SERVICE).status_code == 200


def test_opening_a_lead_is_audited_and_shows_personal_data(org, people):
    lead = make_lead(org)
    res = people["operator"].get(f"/api/v1/leads/{lead.id}/")
    assert res.status_code == 200
    body = res.json()
    assert body["email"] == lead.email
    assert {"purpose": "LAW_FIRM_SHARING", "channel": "NONE"}.items() <= body["consents"][0].items()
    assert AuditLog.objects.filter(action="lead.viewed", entity_id=str(lead.id)).exists()


def test_owner_must_be_staff_and_lawyer_cannot_assign(org, people):
    lead = make_lead(org)
    url = f"/api/v1/leads/{lead.id}/owner/"
    res = people["admin"].post(
        url, {"owner_id": str(people["operator_id"])}, content_type="application/json"
    )
    assert res.status_code == 200
    assert res.json()["owner_name"]
    assert str(lead.id) in board_ids(people["operator"], owner="me")

    bad = people["admin"].post(
        url, {"owner_id": str(people["lawyer_id"])}, content_type="application/json"
    )
    assert bad.status_code == 409
    assert (
        people["lawyer"].post(url, {"owner_id": None}, content_type="application/json").status_code
        == 403
    )


def test_notes_are_encrypted_and_history_is_append_only(org, people):
    lead = make_lead(org)
    res = people["operator"].post(
        f"/api/v1/leads/{lead.id}/notes/",
        {"body": "Ligou às 14h, tem 3 vínculos."},
        content_type="application/json",
    )
    assert res.status_code == 201
    assert res.json()["activities"][0]["note"] == "Ligou às 14h, tem 3 vínculos."
    with connection.cursor() as cur:
        cur.execute("SELECT note FROM crm_leadactivity WHERE kind = 'NOTE'")
        (raw,) = cur.fetchone()
    assert "vínculos" not in raw
    note = LeadActivity.objects.get(kind="NOTE")
    with pytest.raises(AppendOnlyError):
        note.delete()


def test_leads_are_isolated_by_organization(org, people, make_org, make_member, client_for):
    lead = make_lead(org)
    other = client_for(make_member(make_org("Outra"), Membership.Role.ADMIN))
    assert other.get(f"/api/v1/leads/{lead.id}/").status_code == 404
    assert str(lead.id) not in board_ids(other)
    assert move(other, lead, Stage.IN_SERVICE).status_code == 404


def test_search_by_exact_email_without_decrypting(org, people):
    target = make_lead(org, name="Dr. Paulo")
    livia = make_lead(org, name="Dra. Lívia")
    assert board_ids(people["operator"], q=target.email.upper()) == {str(target.id)}
    assert board_ids(people["operator"], q="lívia") == {str(livia.id)}


def test_prequalification_requires_the_questionnaire(org, people):
    lead = make_lead(org, Stage.IN_SERVICE)
    res = move(people["operator"], lead, Stage.PREQUALIFIED)
    assert res.status_code == 409
    assert "questionário" in res.json()["detail"]
    answer(org, lead)
    assert move(people["operator"], lead, Stage.PREQUALIFIED).status_code == 200


def test_forwarding_requires_the_doctor_to_want_the_review(org, people):
    lead = make_lead(org, Stage.DOCUMENTS_RECEIVED)
    answer(org, lead, wants_law_firm_review=False)
    res = move(people["operator"], lead, Stage.FORWARDED)
    assert res.status_code == 409
    assert "não pediu" in res.json()["detail"]
    answer(org, lead)  # nova versão: agora quer a avaliação
    assert move(people["operator"], lead, Stage.FORWARDED).status_code == 200
