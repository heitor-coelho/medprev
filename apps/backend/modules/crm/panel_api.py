"""API do painel de atendimento (Kanban e ficha do lead)."""

from collections.abc import Callable, Iterable
from typing import Any
from uuid import UUID

from django.http import HttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.accounts.public import Role, current_membership, members, require_roles, user_names
from modules.audit.public import record as audit
from modules.consent.public import Channel, Purpose, current_state, subjects_with_active_grant
from shared.infrastructure.operation_mode import AssistedOnly, AssistedOnlyForWrites

from . import captured, workflow
from .models import Lead, LeadActivity

PANEL_ROLES = (Role.ADMIN, Role.OPERATOR, Role.LAWYER)


# --- formatos de resposta (documentação da API) ---------------------------------


class CardOut(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    uf = serializers.CharField()
    income_sources = serializers.CharField()
    stage = serializers.CharField()
    owner_id = serializers.UUIDField(allow_null=True)
    owner_name = serializers.CharField(allow_null=True)
    utm_source = serializers.CharField()
    utm_campaign = serializers.CharField()
    campaign_approved = serializers.BooleanField()
    whatsapp_authorized = serializers.BooleanField()
    submissions = serializers.IntegerField()
    last_submitted_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class ColumnOut(serializers.Serializer[Any]):
    stage = serializers.CharField()
    stage_label = serializers.CharField()
    count = serializers.IntegerField()
    leads = CardOut(many=True)


class AttributionOut(serializers.Serializer[Any]):
    utm_source = serializers.CharField()
    utm_medium = serializers.CharField()
    utm_campaign = serializers.CharField()
    campaign_id = serializers.UUIDField(allow_null=True)
    unapproved_campaign = serializers.BooleanField()
    referrer_host = serializers.CharField()
    landing_path = serializers.CharField()


class ConsentOut(serializers.Serializer[Any]):
    purpose = serializers.CharField()
    channel = serializers.CharField()
    granted = serializers.BooleanField()
    text_version = serializers.IntegerField()
    since = serializers.DateTimeField()


class ActivityOut(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    kind = serializers.CharField()
    kind_label = serializers.CharField()
    actor_name = serializers.CharField(allow_null=True)
    details = serializers.JSONField()
    note = serializers.CharField()
    occurred_at = serializers.DateTimeField()


class DetailOut(CardOut):
    email = serializers.EmailField()
    phone = serializers.CharField()
    created_at = serializers.DateTimeField()
    attribution = AttributionOut(allow_null=True)
    consents = ConsentOut(many=True)
    activities = ActivityOut(many=True)


class MemberOut(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    name = serializers.CharField()
    role = serializers.CharField()


def _viewer(request: Request) -> workflow.Viewer:
    m = current_membership(request)
    return workflow.Viewer(organization_id=m.organization_id, user_id=m.user_id, role=m.role)


def _run[T](fn: Callable[[], T]) -> T:
    try:
        return fn()
    except workflow.LeadNotFoundError as exc:
        raise NotFound(str(exc)) from exc


def _whatsapp(ids: Iterable[UUID]) -> set[UUID]:
    return subjects_with_active_grant(list(ids), Purpose.SERVICE_CONTACT, Channel.WHATSAPP)


def _card(lead: Lead, names: dict[UUID, str], whatsapp: set[UUID]) -> dict[str, Any]:
    attribution = getattr(lead, "attribution", None)
    return {
        "id": lead.id,
        "full_name": lead.full_name,
        "uf": lead.uf,
        "income_sources": lead.income_sources,
        "stage": lead.stage,
        "owner_id": lead.owner_id,
        "owner_name": names.get(lead.owner_id) if lead.owner_id else None,
        "utm_source": attribution.utm_source if attribution else "",
        "utm_campaign": attribution.utm_campaign if attribution else "",
        "campaign_approved": bool(attribution and attribution.campaign_id),
        "whatsapp_authorized": lead.id in whatsapp,
        "submissions": lead.submissions,
        "last_submitted_at": lead.last_submitted_at,
        "updated_at": lead.updated_at,
    }


def _detail(lead: Lead) -> dict[str, Any]:
    activities = list(LeadActivity.objects.filter(lead=lead).order_by("-occurred_at", "-id"))
    people = [a.actor_id for a in activities if a.actor_id]
    if lead.owner_id:
        people.append(lead.owner_id)
    names = user_names(people)
    attribution = getattr(lead, "attribution", None)
    return {
        **_card(lead, names, _whatsapp([lead.id])),
        "email": lead.email,
        "phone": lead.phone,
        "created_at": lead.created_at,
        "attribution": (
            {
                "utm_source": attribution.utm_source,
                "utm_medium": attribution.utm_medium,
                "utm_campaign": attribution.utm_campaign,
                "campaign_id": attribution.campaign_id,
                "unapproved_campaign": attribution.unapproved_campaign,
                "referrer_host": attribution.referrer_host,
                "landing_path": attribution.landing_path,
            }
            if attribution
            else None
        ),
        "consents": [
            {
                "purpose": s.purpose,
                "channel": s.channel,
                "granted": s.granted,
                "text_version": s.text_version,
                "since": s.since,
            }
            for s in current_state(lead.id)
        ],
        "activities": [
            {
                "id": a.id,
                "kind": a.kind,
                "kind_label": LeadActivity.Kind(a.kind).label,
                "actor_name": names.get(a.actor_id) if a.actor_id else None,
                "details": a.data,
                "note": a.note,
                "occurred_at": a.occurred_at,
            }
            for a in activities
        ],
    }


class LeadBoardView(APIView):
    """Kanban: etapas visíveis ao papel, com total e leads mais recentes."""

    permission_classes = [require_roles(*PANEL_ROLES)]

    @extend_schema(responses=ColumnOut(many=True))
    def get(self, request: Request) -> Response:
        columns = workflow.board(_viewer(request), request.query_params.dict())
        leads = [lead for c in columns for lead in c["leads"]]
        names = user_names(lead.owner_id for lead in leads if lead.owner_id)
        whatsapp = _whatsapp(lead.id for lead in leads)
        labels = dict(Lead.Stage.choices)
        return Response(
            [
                {
                    "stage": c["stage"],
                    "stage_label": labels[c["stage"]],
                    "count": c["count"],
                    "leads": [_card(lead, names, whatsapp) for lead in c["leads"]],
                }
                for c in columns
            ]
        )


class TeamView(APIView):
    """Pessoas que podem ser responsáveis por um lead."""

    permission_classes = [require_roles(Role.ADMIN, Role.OPERATOR)]

    @extend_schema(responses=MemberOut(many=True))
    def get(self, request: Request) -> Response:
        org = current_membership(request).organization_id
        team = members(org, (Role.ADMIN, Role.OPERATOR))
        return Response([{"id": uid, "name": name, "role": role} for uid, name, role in team])


class LeadDetailView(APIView):
    permission_classes = [require_roles(*PANEL_ROLES)]

    @extend_schema(responses=DetailOut)
    def get(self, request: Request, pk: UUID) -> Response:
        viewer = _viewer(request)
        lead = _run(lambda: workflow.open_lead(viewer, pk))
        return Response(_detail(lead))


class StageSerializer(serializers.Serializer[dict[str, Any]]):
    stage = serializers.ChoiceField(choices=Lead.Stage.choices)
    note = serializers.CharField(required=False, allow_blank=True, max_length=5000)


class LeadStageView(APIView):
    permission_classes = [require_roles(*PANEL_ROLES), AssistedOnly]

    @extend_schema(request=StageSerializer, responses=DetailOut)
    def post(self, request: Request, pk: UUID) -> Response:
        data = StageSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        viewer = _viewer(request)
        stage, note = data.validated_data["stage"], data.validated_data.get("note", "")
        lead = _run(lambda: workflow.change_stage(viewer, pk, stage, note))
        return Response(_detail(lead))


class OwnerSerializer(serializers.Serializer[dict[str, Any]]):
    owner_id = serializers.UUIDField(allow_null=True)


class LeadOwnerView(APIView):
    permission_classes = [require_roles(Role.ADMIN, Role.OPERATOR), AssistedOnly]

    @extend_schema(request=OwnerSerializer, responses=DetailOut)
    def post(self, request: Request, pk: UUID) -> Response:
        data = OwnerSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        viewer = _viewer(request)
        owner = data.validated_data["owner_id"]
        lead = _run(lambda: workflow.assign(viewer, pk, owner))
        return Response(_detail(lead))


class NoteSerializer(serializers.Serializer[dict[str, Any]]):
    body = serializers.CharField(max_length=5000)


class LeadNotesView(APIView):
    permission_classes = [require_roles(*PANEL_ROLES), AssistedOnlyForWrites]

    @extend_schema(request=NoteSerializer, responses={201: DetailOut})
    def post(self, request: Request, pk: UUID) -> Response:
        data = NoteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        viewer = _viewer(request)
        body = data.validated_data["body"]
        _run(lambda: workflow.add_note(viewer, pk, body))
        lead = _run(lambda: workflow.get_visible(viewer, pk))
        return Response(_detail(lead), status=status.HTTP_201_CREATED)


# --- captados (modo automático) ---------------------------------------------------------


class CapturedRowOut(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    protocol = serializers.CharField()
    full_name = serializers.CharField()
    uf = serializers.CharField()
    campaign = serializers.CharField()
    utm_source = serializers.CharField()
    created_at = serializers.DateTimeField()
    stage = serializers.CharField()
    stage_label = serializers.CharField()
    whatsapp = serializers.CharField()


class CapturedOut(serializers.Serializer[Any]):
    total = serializers.IntegerField()
    results = CapturedRowOut(many=True)


CAPTURED_PARAMS = [
    OpenApiParameter("days", int, required=False),
    OpenApiParameter("uf", str, required=False),
    OpenApiParameter("campaign_id", UUID, required=False),
    OpenApiParameter("stage", str, required=False),
]


class CapturedListView(APIView):
    """Médicos captados, com protocolo e situação (ADMIN). WhatsApp só dos encaminhados."""

    permission_classes = [require_roles(Role.ADMIN)]

    @extend_schema(parameters=CAPTURED_PARAMS, responses=CapturedOut)
    def get(self, request: Request) -> Response:
        org = current_membership(request).organization_id
        qs = captured.query(org, captured.Filters.parse(request.query_params.dict()))
        leads = list(qs[: captured.LIST_LIMIT])
        return Response({"total": qs.count(), "results": captured.rows(org, leads)})


class CapturedCsvView(APIView):
    """Exportação CSV sem nome, telefone ou e-mail. Fica registrada na auditoria."""

    permission_classes = [require_roles(Role.ADMIN)]

    @extend_schema(parameters=CAPTURED_PARAMS, responses={(200, "text/csv"): OpenApiTypes.STR})
    def get(self, request: Request) -> HttpResponse:
        m = current_membership(request)
        f = captured.Filters.parse(request.query_params.dict())
        data = captured.rows(m.organization_id, list(captured.query(m.organization_id, f)))
        audit(
            "lead.export",
            actor_id=m.user_id,
            organization_id=m.organization_id,
            entity_type="lead",
            request=request._request,
            metadata={"rows": len(data), "days": f.days, "uf": f.uf, "stage": f.stage},
        )
        response = HttpResponse(captured.to_csv(data), content_type="text/csv; charset=utf-8")
        stamp = timezone.localdate().isoformat()
        response["Content-Disposition"] = f'attachment; filename="captados-{stamp}.csv"'
        response["Cache-Control"] = "no-store"
        return response
