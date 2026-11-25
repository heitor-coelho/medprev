from typing import Any
from uuid import UUID

from django.conf import settings
from django.db.models import QuerySet
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.accounts.public import Role, current_membership, require_roles
from modules.crm.public import lead_exists
from shared.infrastructure.idempotency.decorators import idempotent
from shared.infrastructure.request import client_ip

from . import services
from .models import Channel, ConsentRecord, ConsentText, Purpose, Source

STAFF = (Role.ADMIN, Role.OPERATOR)
READERS = (Role.ADMIN, Role.OPERATOR, Role.LAWYER)


# --- serializers ------------------------------------------------------------------


class ConsentTextSerializer(serializers.ModelSerializer[ConsentText]):
    class Meta:
        model = ConsentText
        fields = [
            "id",
            "purpose",
            "channel",
            "version",
            "body",
            "body_sha256",
            "status",
            "created_by",
            "approved_by",
            "approved_at",
            "retired_at",
            "created_at",
        ]
        read_only_fields = [f for f in fields if f not in ("purpose", "channel", "body")]


class ConsentRecordSerializer(serializers.ModelSerializer[ConsentRecord]):
    text_version = serializers.IntegerField(source="text.version", read_only=True)

    class Meta:
        model = ConsentRecord
        fields = [
            "id",
            "subject_id",
            "purpose",
            "channel",
            "action",
            "text",
            "text_version",
            "source",
            "evidence",
            "actor_id",
            "occurred_at",
        ]


class GrantSerializer(serializers.Serializer[dict[str, Any]]):
    subject_id = serializers.UUIDField()
    purpose = serializers.ChoiceField(choices=Purpose.choices)
    channel = serializers.ChoiceField(choices=Channel.choices)
    evidence_note = serializers.CharField(
        min_length=10,
        max_length=500,
        help_text="Como a autorização foi obtida (ex.: pedido do médico por e-mail em 12/11).",
    )


class RevokeSerializer(serializers.Serializer[dict[str, Any]]):
    reason = serializers.CharField(required=False, allow_blank=True, max_length=500)


class StateSerializer(serializers.Serializer[Any]):
    purpose = serializers.CharField()
    channel = serializers.CharField()
    granted = serializers.BooleanField()
    record_id = serializers.UUIDField()
    text_version = serializers.IntegerField()
    since = serializers.DateTimeField()


class PreferenceChangeSerializer(serializers.Serializer[dict[str, Any]]):
    purpose = serializers.ChoiceField(choices=Purpose.choices)
    channel = serializers.ChoiceField(choices=Channel.choices)


# --- textos -------------------------------------------------------------------------


class ConsentTextListCreateView(APIView):
    """Versões dos textos de autorização. ADMIN cria rascunhos; advogado aprova."""

    def get_permissions(self) -> list[Any]:
        roles = (Role.ADMIN,) if self.request.method == "POST" else tuple(Role.values)
        return [require_roles(*roles)()]

    @extend_schema(responses=ConsentTextSerializer(many=True))
    def get(self, request: Request) -> Response:
        org_id = current_membership(request).organization_id
        qs = ConsentText.objects.filter(organization_id=org_id).order_by(
            "purpose", "channel", "-version"
        )
        return Response(ConsentTextSerializer(qs, many=True).data)

    @extend_schema(request=ConsentTextSerializer, responses={201: ConsentTextSerializer})
    def post(self, request: Request) -> Response:
        data = ConsentTextSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        m = current_membership(request)
        text = services.create_text(
            m.organization_id,
            data.validated_data["purpose"],
            data.validated_data["channel"],
            data.validated_data["body"],
            m.user_id,
        )
        return Response(ConsentTextSerializer(text).data, status=status.HTTP_201_CREATED)


class ConsentTextApproveView(APIView):
    """Advogado aprova; o ADMIN também, se CONSENT_ADMIN_CAN_APPROVE estiver ligado."""

    def get_permissions(self) -> list[Any]:
        roles = (Role.LAWYER, Role.ADMIN) if settings.CONSENT_ADMIN_CAN_APPROVE else (Role.LAWYER,)
        return [require_roles(*roles)()]

    @extend_schema(request=None, responses=ConsentTextSerializer)
    def post(self, request: Request, pk: UUID) -> Response:
        m = current_membership(request)
        text = services.approve_text(pk, m.organization_id, m.user_id)
        return Response(ConsentTextSerializer(text).data)


# --- registros ---------------------------------------------------------------------


def _org_records(request: Request) -> QuerySet[ConsentRecord]:
    org_id = current_membership(request).organization_id
    return ConsentRecord.objects.filter(organization_id=org_id).select_related("text")


class ConsentListCreateView(APIView):
    def get_permissions(self) -> list[Any]:
        roles = STAFF if self.request.method == "POST" else READERS
        return [require_roles(*roles)()]

    @extend_schema(
        parameters=[OpenApiParameter("subject_id", UUID, required=True)],
        responses=ConsentRecordSerializer(many=True),
    )
    def get(self, request: Request) -> Response:
        subject = request.query_params.get("subject_id")
        try:
            subject_id = UUID(subject or "")
        except ValueError as exc:
            raise ValidationError({"subject_id": "Informe um UUID válido."}) from exc
        qs = _org_records(request).filter(subject_id=subject_id).order_by("-occurred_at", "-id")
        return Response(ConsentRecordSerializer(qs, many=True).data)

    @extend_schema(request=GrantSerializer, responses={201: ConsentRecordSerializer})
    def post(self, request: Request) -> Response:
        data = GrantSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        m = current_membership(request)
        if not lead_exists(m.organization_id, data.validated_data["subject_id"]):
            raise ValidationError({"subject_id": "Lead não encontrado nesta organização."})
        rec = services.grant(
            organization_id=m.organization_id,
            subject_id=data.validated_data["subject_id"],
            purpose=data.validated_data["purpose"],
            channel=data.validated_data["channel"],
            source=Source.OPERATOR,
            evidence={"note": data.validated_data["evidence_note"]},
            actor_id=m.user_id,
        )
        return Response(ConsentRecordSerializer(rec).data, status=status.HTTP_201_CREATED)


class ConsentDetailView(APIView):
    permission_classes = [require_roles(*READERS)]

    @extend_schema(responses=ConsentRecordSerializer)
    def get(self, request: Request, pk: UUID) -> Response:
        rec = _org_records(request).filter(pk=pk).first()
        if rec is None:
            raise NotFound()
        return Response(ConsentRecordSerializer(rec).data)


class ConsentRevokeView(APIView):
    """Revoga a finalidade e o canal do registro indicado (novo registro REVOKED)."""

    permission_classes = [require_roles(*STAFF)]

    @extend_schema(request=RevokeSerializer, responses=ConsentRecordSerializer)
    def post(self, request: Request, pk: UUID) -> Response:
        rec = _org_records(request).filter(pk=pk).first()
        if rec is None:
            raise NotFound()
        data = RevokeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        m = current_membership(request)
        revoked = services.revoke(
            organization_id=m.organization_id,
            subject_id=rec.subject_id,
            purpose=rec.purpose,
            channel=rec.channel,
            source=Source.OPERATOR,
            reason=data.validated_data.get("reason", ""),
            actor_id=m.user_id,
        )
        return Response(ConsentRecordSerializer(revoked).data)


# --- página do titular (link assinado, sem login) -------------------------------------


def _from_token(token: str) -> tuple[UUID, UUID]:
    try:
        return services.read_preferences_token(token)
    except services.ConsentError as exc:
        raise NotFound(str(exc)) from exc


class PreferencesView(APIView):
    """O próprio médico vê e revoga as suas autorizações pelo link recebido."""

    authentication_classes: list[Any] = []
    permission_classes = [AllowAny]

    @extend_schema(responses=StateSerializer(many=True))
    def get(self, request: Request, token: str) -> Response:
        _, subject_id = _from_token(token)
        return Response(StateSerializer(services.current_state(subject_id), many=True).data)

    @extend_schema(request=PreferenceChangeSerializer, responses=StateSerializer(many=True))
    @idempotent
    def post(self, request: Request, token: str) -> Response:
        """Revoga uma autorização. Conceder de novo só pelo formulário, com o texto completo."""
        org_id, subject_id = _from_token(token)
        data = PreferenceChangeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.revoke(
            organization_id=org_id,
            subject_id=subject_id,
            purpose=data.validated_data["purpose"],
            channel=data.validated_data["channel"],
            source=Source.SELF_SERVICE,
            evidence={
                "ip": client_ip(request._request),
                "user_agent": request.headers.get("User-Agent", "")[:300],
            },
        )
        return Response(StateSerializer(services.current_state(subject_id), many=True).data)
