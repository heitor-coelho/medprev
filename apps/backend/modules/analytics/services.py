"""Indicadores agregados: visitas, leads, conversão, origem, custo e tempos."""

import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone

from modules.acquisition.public import campaign_names, spend_by_campaign
from modules.crm.public import lead_metrics

from .models import DailyVisit

BOT = re.compile(r"bot|crawl|spider|slurp|preview|monitor|headless|lighthouse", re.I)
DIRECT = "direto"


def _source(utm_source: str, referrer: str) -> str:
    if utm_source:
        return utm_source.strip().lower()[:100]
    try:
        host = (urlsplit(referrer).hostname or "").removeprefix("www.")
    except ValueError:
        host = ""
    return host[:100] or DIRECT


def record_visit(
    organization_id: UUID,
    path: str,
    utm_source: str,
    utm_campaign: str,
    referrer: str,
    user_agent: str,
) -> bool:
    """Soma 1 no contador do dia. Robôs não contam. Nada identifica o visitante."""
    if not user_agent or BOT.search(user_agent):
        return False
    key = {
        "organization_id": organization_id,
        "day": timezone.localdate(),
        "path": (path or "/").split("?")[0][:120],
        "source": _source(utm_source, referrer),
        "campaign": (utm_campaign or "").strip().lower()[:100],
    }
    with transaction.atomic():
        row, created = DailyVisit.objects.select_for_update().get_or_create(
            **key, defaults={"count": 1}
        )
        if not created:
            DailyVisit.objects.filter(pk=row.pk).update(count=F("count") + 1)
    return True


def period(days: int) -> tuple[date, date]:
    until = timezone.localdate()
    return until - timedelta(days=days - 1), until


def _visits(org: UUID, since: date, until: date) -> Any:
    return DailyVisit.objects.filter(organization_id=org, day__gte=since, day__lte=until)


def _rate(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def overview(org: UUID, since: date, until: date) -> dict[str, Any]:
    leads = lead_metrics(org, since, until)
    visits = _visits(org, since, until)
    total_visits = visits.aggregate(n=Sum("count"))["n"] or 0
    visits_by_day = {
        str(d): n
        for d, n in visits.values_list("day").annotate(n=Sum("count")).values_list("day", "n")
    }
    days = [(since + timedelta(days=i)) for i in range((until - since).days + 1)]
    funnel = {row["stage"]: row["count"] for row in leads["funnel"]}
    spend = sum(spend_by_campaign(org, since, until).values(), Decimal(0))
    return {
        "since": since,
        "until": until,
        "visits": total_visits,
        "leads": leads["total"],
        "visit_to_lead": _rate(leads["total"], total_visits),
        "forwarded": funnel.get("FORWARDED", 0),
        "hired": funnel.get("HIRED", 0),
        "spend": spend,
        "cost_per_lead": round(spend / leads["total"], 2) if leads["total"] and spend else None,
        "series": [
            {
                "day": d,
                "visits": visits_by_day.get(str(d), 0),
                "leads": leads["by_day"].get(str(d), 0),
            }
            for d in days
        ],
    }


def acquisition(org: UUID, since: date, until: date) -> dict[str, Any]:
    leads = lead_metrics(org, since, until)
    visits = _visits(org, since, until)
    visits_by_source = dict(
        visits.values_list("source").annotate(n=Sum("count")).values_list("source", "n")
    )
    leads_by_source = {(k or DIRECT): v for k, v in leads["by_source"].items()}
    sources = sorted(
        set(visits_by_source) | set(leads_by_source), key=lambda s: -leads_by_source.get(s, 0)
    )
    names = campaign_names(org)
    spend = spend_by_campaign(org, since, until)
    campaigns = []
    for cid in sorted(
        set(leads["by_campaign"]) | set(spend), key=lambda c: -leads["by_campaign"].get(c, 0)
    ):
        n = leads["by_campaign"].get(cid, 0)
        cost = spend.get(cid)
        name, utm = names.get(cid, ("Campanha removida", ""))
        campaigns.append(
            {
                "campaign_id": cid,
                "name": name,
                "utm_campaign": utm,
                "leads": n,
                "spend": cost,
                "cost_per_lead": round(cost / n, 2) if cost and n else None,
            }
        )
    return {
        "sources": [
            {
                "source": s,
                "visits": visits_by_source.get(s, 0),
                "leads": leads_by_source.get(s, 0),
                "conversion": _rate(leads_by_source.get(s, 0), visits_by_source.get(s, 0)),
            }
            for s in sources
        ],
        "campaigns": campaigns,
        "by_uf": sorted(
            ({"uf": k, "leads": v} for k, v in leads["by_uf"].items()), key=lambda r: -r["leads"]
        ),
    }


def conversion(org: UUID, since: date, until: date) -> dict[str, Any]:
    leads = lead_metrics(org, since, until)
    labels = leads["stage_labels"]
    first = leads["funnel"][0]["count"] if leads["funnel"] else 0
    return {
        "funnel": [
            {**row, "label": labels[row["stage"]], "share": _rate(row["count"], first)}
            for row in leads["funnel"]
        ],
        "current": [
            {"stage": s, "label": labels[s], "count": leads["by_stage"].get(s, 0)} for s in labels
        ],
        "median_days": [
            {"stage": s, "label": labels[s], "days": d} for s, d in leads["median_days"].items()
        ],
    }
