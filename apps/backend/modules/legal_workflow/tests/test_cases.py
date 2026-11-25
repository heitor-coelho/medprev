import uuid
from typing import Any

import pytest
from django.db import connection

from modules.accounts.models import Membership
from modules.assessments import services as assessments
from modules.consent import services as consent
from modules.consent.models import Channel, Purpose, Source
from modules.crm.models import Lead
from modules.legal_workflow.models import LegalCase, LegalDecision
from shared.infrastructure.append_only import AppendOnlyError
from shared.infrastructure.outbox.service import relay_pending
from shared.utilities.fingerprint import fingerprint

pytestmark = pytest.mark.django_db

ANSWERS: dict[str, Any] = {
    "multiple_jobs": "YES",
    "different_establishments": "YES",
    "individual_contributor": "NO",
    "period": "LAST_5_YEARS",
    "has_cnis_access": "YES",
    "wants_law_firm_review": True,
}


@pytest.fixture
def scenario(make_org, make_member, client_for):
    org = make_org("Operação")
    text = consent.create_text(
        org.id,
        Purpose.LAW_FIRM_SHARING,
        Channel.NONE,
        "Texto aprovado de encaminhamento ao escritório.",
        uuid.uuid4(),
    )
    consent.approve_text(text.id, org.id, uuid.uuid4())
    email = "medica@example.com"
    lead = Lead.objects.create(
        organization_id=org.id,
        full_name="Dra. Ana",
        email=email,
        email_fingerprint=fingerprint("email", email),
        uf="RN",
        stage="DOCUMENTS_RECEIVED",
    )
    consent.grant(
        organization_id=org.id,
        subject_id=lead.id,
        purpose=Purpose.LAW_FIRM_SHARING,
        channel=Channel.NONE,
        source=Source.WEB_FORM,
    )
    assessments.submit(org.id, lead.id, uuid.uuid4(), ANSWERS)
    operator = client_for(make_member(org))
    lawyer = client_for(make_member(org, Membership.Role.LAWYER))
    # Encaminha pela API e entrega o evento (outbox -> Celery síncrono -> handler).
    res = operator.post(
        f"/api/v1/leads/{lead.id}/stage/", {"stage": "FORWARDED"}, content_type="application/json"
    )
    assert res.status_code == 200
    relay_pending()
    return {"org": org, "lead": lead, "operator": operator, "lawyer": lawyer}


def case_of(lead: Lead) -> LegalCase:
    return LegalCase.objects.get(lead_id=lead.id)


def post(client: Any, url: str, body: dict[str, Any] | None = None) -> Any:
    return client.post(url, body or {}, content_type="application/json")


def test_forwarding_opens_a_case_through_the_outbox(scenario):
    case = case_of(scenario["lead"])
    assert case.status == LegalCase.Status.OPEN
    assert LegalDecision.objects.filter(case=case, kind="OPENED").count() == 1
    relay_pending()  # reentrega não duplica
    assert LegalCase.objects.count() == 1

    listing = scenario["lawyer"].get("/api/v1/legal-cases/").json()
    assert [c["lead_name"] for c in listing] == ["Dra. Ana"]


def test_full_review_until_hiring(scenario):
    lawyer, lead = scenario["lawyer"], scenario["lead"]
    base = f"/api/v1/legal-cases/{case_of(lead).id}"

    detail = post(lawyer, f"{base}/start/").json()
    assert detail["status"] == "IN_REVIEW"
    assert detail["assessment"]["multiple_jobs"] == "YES"
    lead.refresh_from_db()
    assert lead.stage == "IN_LEGAL_REVIEW"

    req = post(
        lawyer,
        f"{base}/request-documents/",
        {"documents": ["Contracheques de 2023"], "message": ""},
    )
    assert req.json()["status"] == "AWAITING_DOCUMENTS"

    short = post(lawyer, f"{base}/conclude/", {"outcome": "VIABLE", "reasoning": "ok"})
    assert short.status_code == 409

    done = post(
        lawyer,
        f"{base}/conclude/",
        {
            "outcome": "VIABLE",
            "reasoning": "Recolhimento acima do teto em 2022 e 2023 nos três vínculos.",
        },
    )
    assert done.json()["status"] == "CONCLUDED"
    lead.refresh_from_db()
    assert lead.stage == "REVIEW_DONE"

    assert post(lawyer, f"{base}/hired/").status_code == 200
    lead.refresh_from_db()
    assert lead.stage == "HIRED"
    kinds = [d["kind"] for d in lawyer.get(base + "/").json()["decisions"]]
    assert kinds == ["HIRED", "CONCLUDED", "DOCUMENTS_REQUESTED", "REVIEW_STARTED", "OPENED"]


def test_not_viable_conclusion_and_no_hiring(scenario):
    lawyer, lead = scenario["lawyer"], scenario["lead"]
    base = f"/api/v1/legal-cases/{case_of(lead).id}"
    res = post(
        lawyer,
        f"{base}/conclude/",
        {"outcome": "NOT_VIABLE", "reasoning": "Soma das remunerações abaixo do teto no período."},
    )
    assert res.status_code == 200
    lead.refresh_from_db()
    assert lead.stage == "NOT_VIABLE"
    assert post(lawyer, f"{base}/hired/").status_code == 409


def test_only_lawyers_act_and_reasoning_is_encrypted(scenario):
    base = f"/api/v1/legal-cases/{case_of(scenario['lead']).id}"
    assert post(scenario["operator"], f"{base}/start/").status_code == 403
    assert scenario["operator"].get(base + "/").status_code == 200  # equipe acompanha

    post(
        scenario["lawyer"],
        f"{base}/conclude/",
        {"outcome": "NOT_VIABLE", "reasoning": "Justificativa sigilosa do advogado sobre o caso."},
    )
    with connection.cursor() as cur:
        cur.execute("SELECT reasoning FROM legal_workflow_legaldecision WHERE kind = 'CONCLUDED'")
        (raw,) = cur.fetchone()
    assert "sigilosa" not in raw
    with pytest.raises(AppendOnlyError):
        LegalDecision.objects.get(kind="CONCLUDED").delete()


def test_case_disappears_for_lawyer_when_doctor_revokes(scenario):
    org, lead = scenario["org"], scenario["lead"]
    consent.revoke(
        organization_id=org.id,
        subject_id=lead.id,
        purpose=Purpose.LAW_FIRM_SHARING,
        channel=Channel.NONE,
        source=Source.SELF_SERVICE,
    )
    assert scenario["lawyer"].get("/api/v1/legal-cases/").json() == []
    assert scenario["lawyer"].get(f"/api/v1/legal-cases/{case_of(lead).id}/").status_code == 404
