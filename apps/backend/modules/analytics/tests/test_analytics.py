import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.utils import timezone

from modules.accounts.models import Membership
from modules.acquisition import services as campaigns
from modules.analytics.models import DailyVisit
from modules.crm.models import Lead, LeadActivity, LeadAttribution
from shared.utilities.fingerprint import fingerprint

pytestmark = pytest.mark.django_db
BROWSER = "Mozilla/5.0 (Windows NT 10.0) Chrome/131.0"


@pytest.fixture
def org(make_org, settings):
    org = make_org("Operação")
    settings.PUBLIC_ORGANIZATION_ID = str(org.id)
    return org


def visit(client: Any, ua: str = BROWSER, **body: str) -> Any:
    return client.post(
        "/api/v1/analytics/visit/",
        {"path": "/", **body},
        content_type="application/json",
        HTTP_USER_AGENT=ua,
    )


def make_lead(
    org: Any, stage: str = "NEW", source: str = "instagram", uf: str = "RN", campaign: Any = None
) -> Lead:
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    lead = Lead.objects.create(
        organization_id=org.id,
        full_name="Fulana de Tal",
        email=email,
        email_fingerprint=fingerprint("email", email),
        uf=uf,
        stage=stage,
    )
    LeadAttribution.objects.create(lead=lead, utm_source=source, campaign_id=campaign)
    return lead


def moved(lead: Lead, to: str, hours_after: float) -> None:
    LeadActivity.objects.create(
        lead=lead,
        kind=LeadActivity.Kind.STAGE_CHANGED,
        data={"from": "x", "to": to},
        occurred_at=lead.created_at + timedelta(hours=hours_after),
    )


def test_visits_are_counted_without_identifying_anyone(org, client):
    assert visit(client, utm_source="Instagram", utm_campaign="CNIS-Nov").status_code == 204
    visit(client, utm_source="instagram", utm_campaign="cnis-nov")
    visit(client, referrer="https://www.google.com/search?q=teto+inss")
    visit(client)
    visit(client, ua="Googlebot/2.1")  # robô não conta
    rows = {(r.source, r.campaign): r.count for r in DailyVisit.objects.all()}
    assert rows == {("instagram", "cnis-nov"): 2, ("google.com", ""): 1, ("direto", ""): 1}
    columns = {f.name for f in DailyVisit._meta.get_fields()}
    assert not columns & {"ip", "user_agent", "session", "cookie", "visitor_id"}


def test_overview_kpis_and_cost_per_lead(org, make_member, client_for, client):
    analyst = client_for(make_member(org, Membership.Role.ANALYST))
    for _ in range(4):
        visit(client, utm_source="instagram")
    camp = campaigns.create(
        org.id,
        uuid.uuid4(),
        {
            "name": "Carrossel",
            "channel": "INSTAGRAM",
            "utm_source": "instagram",
            "utm_medium": "carrossel",
            "utm_campaign": "cnis",
            "landing_path": "/",
            "content": "Texto da campanha.",
        },
    )
    campaigns.set_spend(camp.id, org.id, uuid.uuid4(), timezone.localdate(), Decimal("300.00"))
    make_lead(org, campaign=camp.id)
    make_lead(org, stage="FORWARDED", campaign=camp.id)

    data = analyst.get("/api/v1/analytics/overview/?days=30").json()
    assert data["visits"] == 4
    assert data["leads"] == 2
    assert data["visit_to_lead"] == 50.0
    assert data["forwarded"] == 1
    assert Decimal(data["cost_per_lead"]) == Decimal("150.00")
    assert len(data["series"]) == 30
    assert data["series"][-1]["leads"] == 2

    acq = analyst.get("/api/v1/analytics/acquisition/").json()
    assert acq["campaigns"][0]["name"] == "Carrossel"
    assert Decimal(acq["campaigns"][0]["cost_per_lead"]) == Decimal("150.00")
    assert acq["sources"][0] == {"source": "instagram", "visits": 4, "leads": 2, "conversion": 50.0}
    assert acq["by_uf"] == [{"uf": "RN", "leads": 2}]


def test_funnel_counts_skipped_stages_and_median_times(org, make_member, client_for):
    admin = client_for(make_member(org, Membership.Role.ADMIN))
    a = make_lead(org, stage="FORWARDED")
    moved(a, "IN_SERVICE", 2)
    moved(a, "FORWARDED", 50)
    b = make_lead(org, stage="DOCUMENTS_RECEIVED")  # pulou etapas: conta as anteriores
    moved(b, "IN_SERVICE", 4)
    make_lead(org)

    data = admin.get("/api/v1/analytics/conversion/").json()
    funnel = {row["stage"]: row["count"] for row in data["funnel"]}
    assert funnel["NEW"] == 3
    assert funnel["IN_SERVICE"] == 2
    assert funnel["DOCUMENTS_RECEIVED"] == 2
    assert funnel["FORWARDED"] == 1
    assert funnel["HIRED"] == 0
    times = {row["stage"]: row["days"] for row in data["median_days"]}
    assert times["IN_SERVICE"] == 0.1  # mediana de 2 h e 4 h
    assert times["FORWARDED"] == 2.1


def test_reports_are_aggregated_and_restricted(org, make_member, client_for, make_org):
    lawyer = client_for(make_member(org, Membership.Role.LAWYER))
    assert lawyer.get("/api/v1/analytics/overview/").status_code == 403
    make_lead(org)
    other = client_for(make_member(make_org("Outra"), Membership.Role.ADMIN))
    assert other.get("/api/v1/analytics/overview/").json()["leads"] == 0
    admin = client_for(make_member(org, Membership.Role.ADMIN))
    body = str(admin.get("/api/v1/analytics/overview/").json())
    assert "Fulana" not in body
    assert "@example.com" not in body


def test_only_admin_sets_campaign_spend(org, make_member, client_for):
    camp = campaigns.create(
        org.id,
        uuid.uuid4(),
        {
            "name": "Google",
            "channel": "GOOGLE",
            "utm_source": "google",
            "utm_medium": "cpc",
            "utm_campaign": "teto",
            "landing_path": "/",
            "content": "Anúncio.",
        },
    )
    url = f"/api/v1/campaigns/{camp.id}/spend/"
    operator = client_for(make_member(org))
    admin = client_for(make_member(org, Membership.Role.ADMIN))
    body = {"month": "2026-11-15", "amount": "250.00"}
    assert operator.post(url, body, content_type="application/json").status_code == 403
    assert admin.post(url, body, content_type="application/json").status_code == 200
    assert (
        admin.post(url, {**body, "amount": "400.00"}, content_type="application/json").status_code
        == 200
    )
    assert admin.get(url).json() == [{"month": "2026-11-01", "amount": "400.00"}]
