import uuid
from typing import Any

import pytest

from modules.accounts.models import Membership
from modules.assessments import services
from modules.assessments.models import Assessment
from modules.crm.models import Lead
from shared.infrastructure.append_only import AppendOnlyError
from shared.utilities.fingerprint import fingerprint

pytestmark = pytest.mark.django_db

ANSWERS: dict[str, Any] = {
    "multiple_jobs": "YES",
    "different_establishments": "YES",
    "individual_contributor": "UNSURE",
    "period": "LAST_5_YEARS",
    "has_cnis_access": "NO",
    "wants_law_firm_review": True,
}


def make_lead(org: Any, stage: str = "IN_SERVICE") -> Lead:
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    return Lead.objects.create(
        organization_id=org.id,
        full_name="Dra. Ana",
        email=email,
        email_fingerprint=fingerprint("email", email),
        uf="RN",
        stage=stage,
    )


def test_corrections_create_new_versions(make_org):
    org = make_org()
    lead = make_lead(org)
    first = services.submit(org.id, lead.id, uuid.uuid4(), ANSWERS)
    second = services.submit(org.id, lead.id, uuid.uuid4(), {**ANSWERS, "has_cnis_access": "YES"})
    assert (first.version, second.version) == (1, 2)
    assert services.latest(lead.id) == second
    assert services.status(lead.id).completed is True
    with pytest.raises(AppendOnlyError):
        first.save()


def test_custom_period_needs_valid_years(make_org):
    org = make_org()
    lead = make_lead(org)
    with pytest.raises(services.AssessmentError):
        services.submit(org.id, lead.id, uuid.uuid4(), {**ANSWERS, "period": "CUSTOM"})
    with pytest.raises(services.AssessmentError):
        services.submit(
            org.id,
            lead.id,
            uuid.uuid4(),
            {**ANSWERS, "period": "CUSTOM", "period_from_year": 2024, "period_to_year": 2020},
        )
    ok = services.submit(
        org.id,
        lead.id,
        uuid.uuid4(),
        {**ANSWERS, "period": "CUSTOM", "period_from_year": 2019, "period_to_year": 2024},
    )
    assert ok.period_from_year == 2019


def test_operator_fills_and_lawyer_only_reads_forwarded(make_org, make_member, client_for):
    org = make_org()
    operator = client_for(make_member(org))
    lawyer = client_for(make_member(org, Membership.Role.LAWYER))
    analyst = client_for(make_member(org, Membership.Role.ANALYST))
    lead = make_lead(org)

    res = operator.post(
        "/api/v1/assessments/",
        {"lead_id": str(lead.id), **ANSWERS},
        content_type="application/json",
    )
    assert res.status_code == 201
    assert res.json()["version"] == 1
    assert "eligib" not in str(res.json()).lower()  # questionário não emite parecer

    url = f"/api/v1/assessments/?lead_id={lead.id}"
    assert operator.get(url).status_code == 200
    assert lawyer.get(url).status_code == 404  # lead ainda não encaminhado
    assert analyst.get(url).status_code == 403
    body = {"lead_id": str(lead.id), **ANSWERS}
    assert (
        lawyer.post("/api/v1/assessments/", body, content_type="application/json").status_code
        == 403
    )


def test_unknown_lead_is_rejected(make_org, make_member, client_for):
    org = make_org()
    operator = client_for(make_member(org))
    other_lead = make_lead(make_org("Outra"))
    res = operator.post(
        "/api/v1/assessments/",
        {"lead_id": str(other_lead.id), **ANSWERS},
        content_type="application/json",
    )
    assert res.status_code == 404
    assert not Assessment.objects.exists()
