from typing import Any
from uuid import UUID

from django.db.models import QuerySet
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.accounts.public import Role, current_membership, require_roles

from . import services
from .models import Campaign

EDITORS = (Role.ADMIN, Role.OPERATOR)


class CampaignSerializer(serializers.ModelSerializer[Campaign]):
    class Meta:
        model = Campaign
        fields = [
            "id",
            "name",
            "channel",
            "utm_source",
            "utm_medium",
            "utm_campaign",
            "landing_path",
            "content",
            "status",
            "created_by",
            "submitted_at",
            "reviewed_by",
            "reviewed_at",
            "review_notes",
            "approved_content_sha256",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [f for f in fields if f not in services.EDITABLE_FIELDS]

    def validate_landing_path(self, value: str) -> str:
        if not value.startswith("/") or value.startswith("//"):
            raise serializers.ValidationError("Use um caminho do próprio site, começando com /.")
        return value


class ReviewSerializer(serializers.Serializer[dict[str, Any]]):
    decision = serializers.ChoiceField(choices=[("approve", "Aprovar"), ("reject", "Recusar")])
    notes = serializers.CharField(required=False, allow_blank=True, max_length=4000)


def _qs(request: Request) -> QuerySet[Campaign]:
    return Campaign.objects.filter(organization_id=current_membership(request).organization_id)


def _get(request: Request, pk: UUID) -> Campaign:
    campaign = _qs(request).filter(pk=pk).first()
    if campaign is None:
        raise NotFound()
    return campaign


class CampaignListCreateView(APIView):
    def get_permissions(self) -> list[Any]:
        roles = EDITORS if self.request.method == "POST" else tuple(Role.values)
        return [require_roles(*roles)()]

    @extend_schema(
        parameters=[OpenApiParameter("status", str, enum=Campaign.Status.values)],
        responses=CampaignSerializer(many=True),
    )
    def get(self, request: Request) -> Response:
        qs = _qs(request).order_by("-created_at")
        wanted = request.query_params.get("status")
        if wanted:
            qs = qs.filter(status=wanted)
        return Response(CampaignSerializer(qs, many=True).data)

    @extend_schema(request=CampaignSerializer, responses={201: CampaignSerializer})
    def post(self, request: Request) -> Response:
        data = CampaignSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        m = current_membership(request)
        campaign = services.create(m.organization_id, m.user_id, data.validated_data)
        return Response(CampaignSerializer(campaign).data, status=status.HTTP_201_CREATED)


class CampaignDetailView(APIView):
    def get_permissions(self) -> list[Any]:
        roles = EDITORS if self.request.method == "PATCH" else tuple(Role.values)
        return [require_roles(*roles)()]

    @extend_schema(responses=CampaignSerializer)
    def get(self, request: Request, pk: UUID) -> Response:
        return Response(CampaignSerializer(_get(request, pk)).data)

    @extend_schema(request=CampaignSerializer, responses=CampaignSerializer)
    def patch(self, request: Request, pk: UUID) -> Response:
        campaign = _get(request, pk)
        data = CampaignSerializer(campaign, data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        m = current_membership(request)
        updated = services.update(pk, m.organization_id, m.user_id, data.validated_data)
        return Response(CampaignSerializer(updated).data)


class CampaignSubmitView(APIView):
    permission_classes = [require_roles(*EDITORS)]

    @extend_schema(request=None, responses=CampaignSerializer)
    def post(self, request: Request, pk: UUID) -> Response:
        _get(request, pk)
        m = current_membership(request)
        return Response(CampaignSerializer(services.submit(pk, m.organization_id, m.user_id)).data)


class CampaignApproveView(APIView):
    """Revisão jurídica: só usuários com papel de advogado."""

    permission_classes = [require_roles(Role.LAWYER)]

    @extend_schema(request=ReviewSerializer, responses=CampaignSerializer)
    def patch(self, request: Request, pk: UUID) -> Response:
        _get(request, pk)
        data = ReviewSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        m = current_membership(request)
        campaign = services.review(
            pk,
            m.organization_id,
            m.user_id,
            approve=data.validated_data["decision"] == "approve",
            notes=data.validated_data.get("notes", ""),
        )
        return Response(CampaignSerializer(campaign).data)


class CampaignArchiveView(APIView):
    permission_classes = [require_roles(*EDITORS)]

    @extend_schema(request=None, responses=CampaignSerializer)
    def post(self, request: Request, pk: UUID) -> Response:
        _get(request, pk)
        m = current_membership(request)
        return Response(CampaignSerializer(services.archive(pk, m.organization_id, m.user_id)).data)


class SpendSerializer(serializers.Serializer[dict[str, Any]]):
    month = serializers.DateField(help_text="Qualquer dia do mês; vale o mês inteiro.")
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)


class CampaignSpendView(APIView):
    """Investimento mensal de uma campanha (para o custo por interessado)."""

    def get_permissions(self) -> list[Any]:
        roles = (
            (Role.ADMIN,)
            if self.request.method == "POST"
            else (Role.ADMIN, Role.OPERATOR, Role.ANALYST)
        )
        return [require_roles(*roles)()]

    @extend_schema(responses=SpendSerializer(many=True))
    def get(self, request: Request, pk: UUID) -> Response:
        campaign = _get(request, pk)
        rows = campaign.spends.order_by("-month").values("month", "amount")
        return Response(SpendSerializer(list(rows), many=True).data)  # type: ignore[arg-type]

    @extend_schema(request=SpendSerializer, responses=SpendSerializer)
    def post(self, request: Request, pk: UUID) -> Response:
        _get(request, pk)
        data = SpendSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        m = current_membership(request)
        spend = services.set_spend(
            pk,
            m.organization_id,
            m.user_id,
            data.validated_data["month"],
            data.validated_data["amount"],
        )
        return Response(SpendSerializer({"month": spend.month, "amount": spend.amount}).data)
