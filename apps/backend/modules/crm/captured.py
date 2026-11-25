"""Captados (modo automático): lista dos pedidos para o ADMIN e exportação sem contato."""

import csv
import io
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID

from django.db.models import QuerySet
from django.utils import timezone

from modules.acquisition.public import campaign_names

from .models import Lead

MAX_DAYS = 366
LIST_LIMIT = 200
# Situação vista pelo ADMIN no modo automático.
OUTCOME_LABELS: dict[str, str] = {
    Lead.Stage.NEW: "Sem autorização de envio",
    Lead.Stage.FORWARDED: "Enviado ao consultor",
    Lead.Stage.HIRED: "Contratou",
    Lead.Stage.CLOSED: "Não seguiu",
}


@dataclass(frozen=True, slots=True)
class Filters:
    days: int = 30
    uf: str = ""
    campaign_id: UUID | None = None
    stage: str = ""

    @classmethod
    def parse(cls, params: dict[str, str]) -> Filters:
        try:
            days = max(1, min(MAX_DAYS, int(params.get("days") or 30)))
        except ValueError:
            days = 30
        try:
            campaign = UUID(params["campaign_id"]) if params.get("campaign_id") else None
        except ValueError:
            campaign = None
        stage = params.get("stage") or ""
        return cls(
            days=days,
            uf=(params.get("uf") or "").upper()[:2],
            campaign_id=campaign,
            stage=stage if stage in Lead.Stage.values else "",
        )


def query(organization_id: UUID, f: Filters) -> QuerySet[Lead]:
    since = timezone.now() - timedelta(days=f.days)
    qs = Lead.objects.filter(organization_id=organization_id, created_at__gte=since)
    if f.uf:
        qs = qs.filter(uf=f.uf)
    if f.campaign_id:
        qs = qs.filter(attribution__campaign_id=f.campaign_id)
    if f.stage:
        qs = qs.filter(stage=f.stage)
    return qs.select_related("attribution").order_by("-created_at")


def stage_label(stage: str) -> str:
    return OUTCOME_LABELS.get(stage) or Lead.Stage(stage).label


def rows(organization_id: UUID, leads: list[Lead]) -> list[dict[str, Any]]:
    names = campaign_names(organization_id)
    out = []
    for lead in leads:
        attribution = getattr(lead, "attribution", None)
        cid = str(attribution.campaign_id) if attribution and attribution.campaign_id else ""
        out.append(
            {
                "id": lead.id,
                "protocol": lead.protocol or "",
                "full_name": lead.full_name,
                "uf": lead.uf,
                "campaign": names.get(cid, ("", ""))[0] if cid else "",
                "utm_source": attribution.utm_source if attribution else "",
                "created_at": lead.created_at,
                "stage": lead.stage,
                "stage_label": stage_label(lead.stage),
                # Só com a autorização de envio (encaminhado): o ADMIN chama no WhatsApp.
                "whatsapp": _digits(lead.phone) if lead.stage != Lead.Stage.NEW else "",
            }
        )
    return out


def _digits(phone: str) -> str:
    d = "".join(c for c in phone or "" if c.isdigit())
    if not d:
        return ""
    return d if d.startswith("55") and len(d) > 11 else "55" + d


def _cell(value: str) -> str:
    """Evita fórmula ao abrir no Excel/Sheets (injeção em CSV)."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def to_csv(data: list[dict[str, Any]]) -> str:
    """Sem nome, telefone ou e-mail: protocolo, UF, origem, data e situação."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["protocolo", "uf", "campanha", "origem", "data", "situacao"])
    for r in data:
        writer.writerow(
            [
                _cell(r["protocol"]),
                r["uf"],
                _cell(r["campaign"]),
                _cell(r["utm_source"]),
                timezone.localtime(r["created_at"]).strftime("%d/%m/%Y %H:%M"),
                r["stage_label"],
            ]
        )
    return "﻿" + buffer.getvalue()  # BOM: Excel abre com acentos certos
