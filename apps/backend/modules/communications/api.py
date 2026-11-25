from typing import Any
from uuid import UUID

from django.conf import settings
from django.db.models import Exists, OuterRef, Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.accounts.public import Role, current_membership, require_roles
from modules.crm.public import can_view
from modules.documents.public import DocumentError, upload_link_path
from shared.infrastructure.operation_mode import AssistedOnly

from . import services
from .models import Communication, Notification, NotificationRead
from .templates import TEMPLATES

STAFF = (Role.ADMIN, Role.OPERATOR)
READERS = (Role.ADMIN, Role.OPERATOR, Role.LAWYER)
SENDABLE = {"document_link"}  # o que a equipe pode disparar pelo painel


class CommunicationOut(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    channel = serializers.CharField()
    template = serializers.CharField()
    template_label = serializers.CharField()
    status = serializers.CharField()
    status_label = serializers.CharField()
    attempts = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    sent_at = serializers.DateTimeField(allow_null=True)


def _out(c: Communication) -> dict[str, Any]:
    return {
        "id": c.id,
        "channel": c.channel,
        "template": c.template,
        "template_label": TEMPLATES[c.template].label if c.template in TEMPLATES else c.template,
        "status": c.status,
        "status_label": Communication.Status(c.status).label,
        "attempts": c.attempts,
        "created_at": c.created_at,
        "sent_at": c.sent_at,
    }


class SendIn(serializers.Serializer[dict[str, Any]]):
    lead_id = serializers.UUIDField()
    channel = serializers.ChoiceField(choices=Communication.Channel.choices)
    template = serializers.ChoiceField(choices=sorted(SENDABLE))


class SendOut(serializers.Serializer[Any]):
    status = serializers.CharField()
    communication_id = serializers.UUIDField(allow_null=True)
    reason = serializers.CharField()


def _check_lead(request: Request, lead_id: UUID) -> None:
    m = current_membership(request)
    if not can_view(m.organization_id, m.user_id, m.role, lead_id):
        raise NotFound("Lead não encontrado.")


class CommunicationListCreateView(APIView):
    def get_permissions(self) -> list[Any]:
        if self.request.method == "POST":
            return [require_roles(*STAFF)(), AssistedOnly()]
        return [require_roles(*READERS)()]

    @extend_schema(
        parameters=[OpenApiParameter("lead_id", UUID, required=True)],
        responses=CommunicationOut(many=True),
    )
    def get(self, request: Request) -> Response:
        try:
            lead_id = UUID(request.query_params.get("lead_id") or "")
        except ValueError as exc:
            raise ValidationError({"lead_id": "Informe um UUID válido."}) from exc
        _check_lead(request, lead_id)
        org = current_membership(request).organization_id
        rows = Communication.objects.filter(organization_id=org, lead_id=lead_id).order_by(
            "-created_at"
        )
        return Response(CommunicationOut([_out(c) for c in rows], many=True).data)

    @extend_schema(request=SendIn, responses={202: SendOut})
    def post(self, request: Request) -> Response:
        data = SendIn(data=request.data)
        data.is_valid(raise_exception=True)
        lead_id = data.validated_data["lead_id"]
        _check_lead(request, lead_id)
        m = current_membership(request)
        context: dict[str, Any] = {}
        if data.validated_data["template"] == "document_link":
            try:
                path = upload_link_path(m.organization_id, lead_id, m.user_id)
            except DocumentError as exc:
                raise ValidationError({"detail": str(exc)}) from exc
            context["upload_url"] = settings.SITE_BASE_URL.rstrip("/") + path
        result = services.request(
            m.organization_id,
            lead_id,
            data.validated_data["channel"],
            data.validated_data["template"],
            context,
            m.user_id,
        )
        body = {
            "status": result.status,
            "communication_id": result.communication_id,
            "reason": result.reason,
        }
        code = status.HTTP_202_ACCEPTED if result.status == "QUEUED" else status.HTTP_409_CONFLICT
        return Response(SendOut(body).data, status=code)


class NotificationOut(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    kind = serializers.CharField()
    kind_label = serializers.CharField()
    lead_id = serializers.UUIDField(allow_null=True)
    created_at = serializers.DateTimeField()
    read = serializers.BooleanField()


class NotificationListOut(serializers.Serializer[Any]):
    unread = serializers.IntegerField()
    items = NotificationOut(many=True)


def _mine(request: Request) -> Any:
    m = current_membership(request)
    return (
        Notification.objects.filter(organization_id=m.organization_id)
        .filter(Q(user_id__isnull=True) | Q(user_id=m.user_id))
        .annotate(
            read=Exists(
                NotificationRead.objects.filter(notification=OuterRef("pk"), user_id=m.user_id)
            )
        )
    )


class NotificationListView(APIView):
    """Avisos da equipe de atendimento (os gerais e os direcionados a mim)."""

    permission_classes = [require_roles(*STAFF)]

    @extend_schema(responses=NotificationListOut)
    def get(self, request: Request) -> Response:
        qs = _mine(request)
        items = [
            {
                "id": n.id,
                "kind": n.kind,
                "kind_label": Notification.Kind(n.kind).label,
                "lead_id": n.lead_id,
                "created_at": n.created_at,
                "read": n.read,
            }
            for n in qs.order_by("-created_at")[:30]
        ]
        return Response(
            NotificationListOut({"unread": qs.filter(read=False).count(), "items": items}).data
        )


class NotificationReadAllView(APIView):
    permission_classes = [require_roles(*STAFF)]

    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request) -> Response:
        user = current_membership(request).user_id
        unread = _mine(request).filter(read=False)
        NotificationRead.objects.bulk_create(
            [NotificationRead(notification=n, user_id=user) for n in unread], ignore_conflicts=True
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
