"""Números agregados do funil para o painel de indicadores (sem dados pessoais)."""

from collections import Counter, defaultdict
from datetime import date, datetime
from statistics import median
from typing import Any
from uuid import UUID

from django.db.models import Count
from django.db.models.functions import TruncDate

from . import pipeline
from .models import Lead, LeadActivity

# Caminho principal do funil, na ordem: alcançar uma etapa conta as anteriores.
FUNNEL = [
    Lead.Stage.NEW,
    Lead.Stage.IN_SERVICE,
    Lead.Stage.PREQUALIFIED,
    Lead.Stage.DOCUMENTS_RECEIVED,
    Lead.Stage.FORWARDED,
    Lead.Stage.REVIEW_DONE,
    Lead.Stage.HIRED,
]
# Marcos para o tempo médio desde o pedido.
MILESTONES = [
    Lead.Stage.IN_SERVICE,
    Lead.Stage.DOCUMENTS_RECEIVED,
    Lead.Stage.FORWARDED,
    Lead.Stage.REVIEW_DONE,
]


def _leads(org: UUID, since: date, until: date) -> Any:
    return Lead.objects.filter(
        organization_id=org, created_at__date__gte=since, created_at__date__lte=until
    )


def lead_counts(org: UUID, since: date, until: date) -> dict[str, Any]:
    qs = _leads(org, since, until)
    by_day = {
        str(row["d"]): row["n"]
        for row in qs.annotate(d=TruncDate("created_at")).values("d").annotate(n=Count("id"))
    }
    by_source = dict(
        qs.values_list("attribution__utm_source")
        .annotate(n=Count("id"))
        .values_list("attribution__utm_source", "n")
    )
    by_campaign = {
        str(k): v
        for k, v in qs.exclude(attribution__campaign_id=None)
        .values_list("attribution__campaign_id")
        .annotate(n=Count("id"))
        .values_list("attribution__campaign_id", "n")
    }
    by_uf = dict(qs.values_list("uf").annotate(n=Count("id")).values_list("uf", "n"))
    by_stage = dict(qs.values_list("stage").annotate(n=Count("id")).values_list("stage", "n"))
    return {
        "total": qs.count(),
        "by_day": by_day,
        "by_source": {(k or ""): v for k, v in by_source.items()},
        "by_campaign": by_campaign,
        "by_uf": by_uf,
        "by_stage": by_stage,
    }


def funnel_and_times(org: UUID, since: date, until: date) -> dict[str, Any]:
    leads = {
        lead_id: (stage, created)
        for lead_id, stage, created in _leads(org, since, until).values_list(
            "id", "stage", "created_at"
        )
    }
    reached: dict[UUID, set[str]] = defaultdict(set)
    first_at: dict[UUID, dict[str, datetime]] = defaultdict(dict)
    for lead_id, data, at in (
        LeadActivity.objects.filter(lead_id__in=list(leads), kind=LeadActivity.Kind.STAGE_CHANGED)
        .order_by("occurred_at")
        .values_list("lead_id", "data", "occurred_at")
    ):
        to = (data or {}).get("to")
        if to:
            reached[lead_id].add(to)
            first_at[lead_id].setdefault(to, at)
    counts: Counter[str] = Counter()
    order: dict[str, int] = {str(s): i for i, s in enumerate(FUNNEL)}
    for lead_id, (stage, _) in leads.items():
        stages = reached[lead_id] | {stage, Lead.Stage.NEW}
        deepest = max((order[s] for s in stages if s in order), default=0)
        for s in FUNNEL[: deepest + 1]:
            counts[s] += 1
    times: dict[str, float | None] = {}
    for milestone in MILESTONES:
        days = [
            (first_at[lead_id][milestone] - created).total_seconds() / 86400
            for lead_id, (_, created) in leads.items()
            if milestone in first_at[lead_id]
        ]
        times[milestone] = round(median(days), 1) if days else None
    return {"funnel": [{"stage": s, "count": counts[s]} for s in FUNNEL], "median_days": times}


def stage_labels() -> dict[str, str]:
    return {s: Lead.Stage(s).label for s in pipeline.ORDER}
