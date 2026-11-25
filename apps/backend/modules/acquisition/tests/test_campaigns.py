import uuid
from typing import Any

import pytest

from modules.accounts.models import Membership
from modules.acquisition import services
from modules.acquisition.models import Campaign
from modules.acquisition.public import approved_campaign
from modules.audit.models import AuditLog
from shared.exceptions import PermissionDeniedError

pytestmark = pytest.mark.django_db

PAYLOAD = {
    "name": "Carrossel CNIS novembro",
    "channel": "INSTAGRAM",
    "utm_source": "instagram",
    "utm_medium": "carrossel",
    "utm_campaign": "cnis-nov-2026",
    "landing_path": "/",
    "content": "Médico, você trabalha em mais de um hospital? Entenda o teto do INSS.",
}


@pytest.fixture
def team(make_org, make_member, client_for):
    org = make_org()
    return {
        "org": org,
        "operator": client_for(make_member(org)),
        "lawyer": client_for(make_member(org, Membership.Role.LAWYER)),
        "analyst": client_for(make_member(org, Membership.Role.ANALYST)),
    }


def create_and_submit(team: Any) -> str:
    created = team["operator"].post("/api/v1/campaigns/", PAYLOAD)
    assert created.status_code == 201
    assert created.json()["status"] == "DRAFT"
    cid = created.json()["id"]
    assert team["operator"].post(f"/api/v1/campaigns/{cid}/submit/").json()["status"] == (
        "PENDING_REVIEW"
    )
    return cid


def review(team: Any, cid: str, decision: str, notes: str = "") -> Any:
    return team["lawyer"].patch(
        f"/api/v1/campaigns/{cid}/approve/",
        {"decision": decision, "notes": notes},
        content_type="application/json",
    )


def test_lawyer_approval_makes_campaign_publishable(team):
    cid = create_and_submit(team)
    assert approved_campaign(team["org"].id, "cnis-nov-2026") is None
    res = review(team, cid, "approve")
    assert res.status_code == 200
    assert res.json()["status"] == "APPROVED"
    assert res.json()["approved_content_sha256"]
    approved = approved_campaign(team["org"].id, "cnis-nov-2026")
    assert approved is not None
    assert approved.id == uuid.UUID(cid)
    assert AuditLog.objects.filter(action="campaign.approved", entity_id=cid).exists()


def test_only_lawyers_review(team):
    cid = create_and_submit(team)
    for who in ("operator", "analyst"):
        res = team[who].patch(
            f"/api/v1/campaigns/{cid}/approve/",
            {"decision": "approve"},
            content_type="application/json",
        )
        assert res.status_code == 403
    assert team["analyst"].post("/api/v1/campaigns/", PAYLOAD).status_code == 403


def test_reviewer_cannot_be_the_author(make_org):
    org = make_org()
    author = uuid.uuid4()
    campaign = services.create(org.id, author, PAYLOAD)
    services.submit(campaign.id, org.id, author)
    with pytest.raises(PermissionDeniedError):
        services.review(campaign.id, org.id, author, approve=True, notes="")


def test_rejection_needs_a_reason_and_can_be_resubmitted(team):
    cid = create_and_submit(team)
    assert review(team, cid, "reject").status_code == 409
    rejected = review(team, cid, "reject", "Tirar a palavra 'garantido'.")
    assert rejected.json()["status"] == "REJECTED"
    edited = team["operator"].patch(
        f"/api/v1/campaigns/{cid}/",
        {"content": "Médico com vários vínculos: entenda o teto do INSS."},
        content_type="application/json",
    )
    assert edited.json()["status"] == "DRAFT"
    assert team["operator"].post(f"/api/v1/campaigns/{cid}/submit/").status_code == 200


def test_editing_an_approved_campaign_invalidates_approval(team):
    cid = create_and_submit(team)
    review(team, cid, "approve")
    edited = team["operator"].patch(
        f"/api/v1/campaigns/{cid}/",
        {"content": PAYLOAD["content"] + " Resultado garantido!"},
        content_type="application/json",
    )
    assert edited.json()["status"] == "DRAFT"
    assert edited.json()["approved_content_sha256"] == ""
    assert approved_campaign(team["org"].id, "cnis-nov-2026") is None
    assert AuditLog.objects.filter(action="campaign.approval_invalidated", entity_id=cid).exists()


def test_same_values_do_not_invalidate(team):
    cid = create_and_submit(team)
    review(team, cid, "approve")
    same = team["operator"].patch(
        f"/api/v1/campaigns/{cid}/", {"name": PAYLOAD["name"]}, content_type="application/json"
    )
    assert same.json()["status"] == "APPROVED"


def test_content_changed_outside_the_service_is_not_publishable(team):
    cid = create_and_submit(team)
    review(team, cid, "approve")
    Campaign.objects.filter(pk=cid).update(content="Alterado direto no banco.")
    assert approved_campaign(team["org"].id, "cnis-nov-2026") is None


def test_campaign_in_review_is_locked(team):
    cid = create_and_submit(team)
    res = team["operator"].patch(
        f"/api/v1/campaigns/{cid}/", {"name": "Outro nome"}, content_type="application/json"
    )
    assert res.status_code == 409


def test_duplicate_utm_and_external_landing_are_rejected(team):
    team["operator"].post("/api/v1/campaigns/", PAYLOAD)
    assert team["operator"].post("/api/v1/campaigns/", PAYLOAD).status_code == 409
    bad = {**PAYLOAD, "utm_campaign": "outra", "landing_path": "https://golpe.example"}
    assert team["operator"].post("/api/v1/campaigns/", bad).status_code == 400


def test_campaigns_are_isolated_by_organization(team, make_org, make_member, client_for):
    cid = create_and_submit(team)
    other = client_for(make_member(make_org("Outra"), Membership.Role.LAWYER))
    assert other.get(f"/api/v1/campaigns/{cid}/").status_code == 404
    res = other.patch(
        f"/api/v1/campaigns/{cid}/approve/",
        {"decision": "approve"},
        content_type="application/json",
    )
    assert res.status_code == 404
