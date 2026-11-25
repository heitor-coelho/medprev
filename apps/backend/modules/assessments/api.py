from typing import Any
from uuid import UUID

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.accounts.public import Role, current_membership, require_roles
from modules.crm.public import can_view
from shared.infrastructure.operation_mode import AssistedOnly

from . import services
from .models import Assessment


class AssessmentSerializer(serializers.ModelSerializer[Assessment]):
    class Meta:
        model = Assessment
        fields = [
            "id",
            "lead_id",
            "version",
            "questionnaire_version",
            *services.ANSWER_FIELDS,
            "filled_by",
            "created_at",
        ]
        read_only_fields = ["id", "version", "questionnaire_version", "filled_by", "created_at"]


def _check_lead(request: Request, lead_id: UUID) -> None:
    m = current_membership(request)
    if not can_view(m.organization_id, m.user_id, m.role, lead_id):
        raise NotFound("Lead não encontrado.")


class AssessmentListCreateView(APIView):
    """Questionário preliminar. A equipe preenche; o escritório consulta."""

    def get_permissions(self) -> list[Any]:
        if self.request.method == "POST":
            return [require_roles(Role.ADMIN, Role.OPERATOR)(), AssistedOnly()]
        return [require_roles(Role.ADMIN, Role.OPERATOR, Role.LAWYER)()]

    @extend_schema(
        parameters=[OpenApiParameter("lead_id", UUID, required=True)],
        responses=AssessmentSerializer(many=True),
    )
    def get(self, request: Request) -> Response:
        try:
            lead_id = UUID(request.query_params.get("lead_id") or "")
        except ValueError as exc:
            raise ValidationError({"lead_id": "Informe um UUID válido."}) from exc
        _check_lead(request, lead_id)
        qs = Assessment.objects.filter(lead_id=lead_id).order_by("-version")
        return Response(AssessmentSerializer(qs, many=True).data)

    @extend_schema(request=AssessmentSerializer, responses={201: AssessmentSerializer})
    def post(self, request: Request) -> Response:
        data = AssessmentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        lead_id = data.validated_data["lead_id"]
        _check_lead(request, lead_id)
        m = current_membership(request)
        assessment = services.submit(m.organization_id, lead_id, m.user_id, data.validated_data)
        return Response(AssessmentSerializer(assessment).data, status=status.HTTP_201_CREATED)


class AssessmentDetailView(APIView):
    permission_classes = [require_roles(Role.ADMIN, Role.OPERATOR, Role.LAWYER)]

    @extend_schema(responses=AssessmentSerializer)
    def get(self, request: Request, pk: UUID) -> Response:
        org = current_membership(request).organization_id
        assessment = Assessment.objects.filter(pk=pk, organization_id=org).first()
        if assessment is None:
            raise NotFound()
        _check_lead(request, assessment.lead_id)
        return Response(AssessmentSerializer(assessment).data)
