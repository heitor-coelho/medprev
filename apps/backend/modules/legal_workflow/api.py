from collections.abc import Callable
from typing import Any
from uuid import UUID

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.accounts.public import Role, current_membership, require_roles, user_names
from modules.assessments.public import latest_answers
from modules.crm.public import can_view, lead_summary
from shared.infrastructure.operation_mode import AssistedOnly

from . import services
from .models import LegalCase, LegalDecision

READERS = (Role.ADMIN, Role.OPERATOR, Role.LAWYER)


class DecisionOut(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    kind = serializers.CharField()
    kind_label = serializers.CharField()
    lawyer_name = serializers.CharField(allow_null=True)
    outcome = serializers.CharField()
    documents = serializers.ListField(child=serializers.CharField())
    reasoning = serializers.CharField()
    occurred_at = serializers.DateTimeField()


class CaseOut(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    lead_id = serializers.UUIDField()
    lead_name = serializers.CharField()
    lead_uf = serializers.CharField()
    lead_stage = serializers.CharField()
    status = serializers.CharField()
    status_label = serializers.CharField()
    outcome = serializers.CharField()
    hired = serializers.BooleanField()
    opened_at = serializers.DateTimeField()


class CaseDetailOut(CaseOut):
    assessment = serializers.JSONField(allow_null=True)
    decisions = DecisionOut(many=True)


def _case(case: LegalCase) -> dict[str, Any] | None:
    lead = lead_summary(case.organization_id, case.lead_id)
    if lead is None:
        return None
    return {
        "id": case.id,
        "lead_id": case.lead_id,
        "lead_name": lead.full_name,
        "lead_uf": lead.uf,
        "lead_stage": lead.stage,
        "status": case.status,
        "status_label": LegalCase.Status(case.status).label,
        "outcome": case.outcome,
        "hired": case.hired,
        "opened_at": case.opened_at,
    }


def _visible_cases(request: Request) -> list[LegalCase]:
    m = current_membership(request)
    cases = LegalCase.objects.filter(organization_id=m.organization_id).order_by("-opened_at")
    return [c for c in cases if can_view(m.organization_id, m.user_id, m.role, c.lead_id)]


def _get(request: Request, pk: UUID) -> LegalCase:
    m = current_membership(request)
    case = LegalCase.objects.filter(pk=pk, organization_id=m.organization_id).first()
    if case is None or not can_view(m.organization_id, m.user_id, m.role, case.lead_id):
        raise NotFound("Caso não encontrado.")
    return case


def _detail(case: LegalCase) -> dict[str, Any]:
    decisions = list(LegalDecision.objects.filter(case=case).order_by("-occurred_at", "-id"))
    names = user_names(d.lawyer_id for d in decisions if d.lawyer_id)
    return {
        **(_case(case) or {}),
        "assessment": latest_answers(case.lead_id),
        "decisions": [
            {
                "id": d.id,
                "kind": d.kind,
                "kind_label": LegalDecision.Kind(d.kind).label,
                "lawyer_name": names.get(d.lawyer_id) if d.lawyer_id else None,
                "outcome": d.outcome,
                "documents": d.documents,
                "reasoning": d.reasoning,
                "occurred_at": d.occurred_at,
            }
            for d in decisions
        ],
    }


class CaseListView(APIView):
    """Casos encaminhados ao escritório (advogado vê só os que pode ver no funil)."""

    permission_classes = [require_roles(*READERS)]

    @extend_schema(
        parameters=[
            OpenApiParameter("status", str, enum=LegalCase.Status.values),
            OpenApiParameter("lead_id", UUID),
        ],
        responses=CaseOut(many=True),
    )
    def get(self, request: Request) -> Response:
        cases = _visible_cases(request)
        if wanted := request.query_params.get("status"):
            cases = [c for c in cases if c.status == wanted]
        if lead := request.query_params.get("lead_id"):
            cases = [c for c in cases if str(c.lead_id) == lead]
        rows = [row for c in cases if (row := _case(c))]
        return Response(CaseOut(rows, many=True).data)


class CaseDetailView(APIView):
    permission_classes = [require_roles(*READERS)]

    @extend_schema(responses=CaseDetailOut)
    def get(self, request: Request, pk: UUID) -> Response:
        return Response(CaseDetailOut(_detail(_get(request, pk))).data)


class RequestDocumentsIn(serializers.Serializer[dict[str, Any]]):
    documents = serializers.ListField(child=serializers.CharField(max_length=200), max_length=20)
    message = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class ConcludeIn(serializers.Serializer[dict[str, Any]]):
    outcome = serializers.ChoiceField(choices=LegalCase.Outcome.choices)
    reasoning = serializers.CharField(max_length=10000)


class _LawyerAction(APIView):
    permission_classes = [require_roles(Role.LAWYER), AssistedOnly]

    def act(
        self, request: Request, pk: UUID, fn: Callable[[UUID, UUID, UUID], LegalCase]
    ) -> Response:
        case = _get(request, pk)
        m = current_membership(request)
        try:
            updated = fn(m.organization_id, case.id, m.user_id)
        except services.CaseNotFoundError as exc:
            raise NotFound(str(exc)) from exc
        return Response(CaseDetailOut(_detail(updated)).data)


class CaseStartView(_LawyerAction):
    @extend_schema(request=None, responses=CaseDetailOut)
    def post(self, request: Request, pk: UUID) -> Response:
        return self.act(request, pk, services.start_review)


class CaseRequestDocumentsView(_LawyerAction):
    @extend_schema(request=RequestDocumentsIn, responses=CaseDetailOut)
    def post(self, request: Request, pk: UUID) -> Response:
        data = RequestDocumentsIn(data=request.data)
        data.is_valid(raise_exception=True)
        docs, msg = data.validated_data["documents"], data.validated_data.get("message", "")
        return self.act(
            request,
            pk,
            lambda org, case, lawyer: services.request_documents(org, case, lawyer, docs, msg),
        )


class CaseConcludeView(_LawyerAction):
    @extend_schema(request=ConcludeIn, responses=CaseDetailOut)
    def post(self, request: Request, pk: UUID) -> Response:
        data = ConcludeIn(data=request.data)
        data.is_valid(raise_exception=True)
        outcome, reasoning = data.validated_data["outcome"], data.validated_data["reasoning"]
        return self.act(
            request,
            pk,
            lambda org, case, lawyer: services.conclude(org, case, lawyer, outcome, reasoning),
        )


class CaseHiredView(_LawyerAction):
    @extend_schema(request=None, responses=CaseDetailOut)
    def post(self, request: Request, pk: UUID) -> Response:
        return self.act(request, pk, services.mark_hired)
