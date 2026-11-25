from collections.abc import Callable
from typing import Any
from uuid import UUID

from django.conf import settings
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from modules.accounts.public import Role, current_membership, require_roles
from modules.crm.public import can_view, lead_summary
from shared.infrastructure.operation_mode import AssistedOnly
from shared.infrastructure.request import client_ip

from . import services
from .models import Document

STAFF = (Role.ADMIN, Role.OPERATOR)
READERS = (Role.ADMIN, Role.OPERATOR, Role.LAWYER)


class DocumentOut(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    lead_id = serializers.UUIDField()
    kind = serializers.CharField()
    kind_label = serializers.CharField(source="get_kind_display")
    status = serializers.CharField()
    status_label = serializers.CharField(source="get_status_display")
    channel = serializers.CharField()
    original_name = serializers.CharField()
    content_type = serializers.CharField()
    size = serializers.IntegerField()
    sha256 = serializers.CharField()
    rejection_reason = serializers.CharField()
    created_at = serializers.DateTimeField()
    uploaded_at = serializers.DateTimeField(allow_null=True)
    scanned_at = serializers.DateTimeField(allow_null=True)


class PublicDocumentOut(serializers.Serializer[Any]):
    """O que o médico vê do próprio envio (sem hash nem caminhos internos)."""

    id = serializers.UUIDField()
    kind_label = serializers.CharField(source="get_kind_display")
    status = serializers.CharField()
    status_label = serializers.CharField(source="get_status_display")
    original_name = serializers.CharField()
    rejection_reason = serializers.CharField()
    created_at = serializers.DateTimeField()


class StartUploadIn(serializers.Serializer[dict[str, Any]]):
    kind = serializers.ChoiceField(choices=Document.Kind.choices)
    file_name = serializers.CharField(max_length=255)
    content_type = serializers.CharField(max_length=64)
    size = serializers.IntegerField(min_value=1)


class StaffStartUploadIn(StartUploadIn):
    lead_id = serializers.UUIDField()


class TicketOut(serializers.Serializer[Any]):
    document_id = serializers.UUIDField()
    upload_url = serializers.CharField()
    content_type = serializers.CharField()
    expires_in = serializers.IntegerField()


class LinkIn(serializers.Serializer[dict[str, Any]]):
    lead_id = serializers.UUIDField()


class LinkOut(serializers.Serializer[Any]):
    token = serializers.CharField()
    path = serializers.CharField()
    expires_at = serializers.DateTimeField()


class DownloadOut(serializers.Serializer[Any]):
    url = serializers.CharField()
    expires_in = serializers.IntegerField()


def _ticket(t: services.UploadTicket) -> dict[str, Any]:
    return {
        "document_id": t.document.id,
        "upload_url": t.upload_url,
        "content_type": t.document.content_type,
        "expires_in": t.expires_in,
    }


def _call[T](fn: Callable[[], T]) -> T:
    try:
        return fn()
    except services.DocumentNotFoundError as exc:
        raise NotFound(str(exc)) from exc
    except services.DocumentError as exc:
        raise ValidationError({"detail": str(exc)}) from exc


def _visible_lead(request: Request, lead_id: UUID) -> None:
    m = current_membership(request)
    if not can_view(m.organization_id, m.user_id, m.role, lead_id):
        raise NotFound("Lead não encontrado.")


# --- painel ------------------------------------------------------------------------


class DocumentListView(APIView):
    permission_classes = [require_roles(*READERS)]

    @extend_schema(
        parameters=[OpenApiParameter("lead_id", UUID, required=True)],
        responses=DocumentOut(many=True),
    )
    def get(self, request: Request) -> Response:
        try:
            lead_id = UUID(request.query_params.get("lead_id") or "")
        except ValueError as exc:
            raise ValidationError({"lead_id": "Informe um UUID válido."}) from exc
        _visible_lead(request, lead_id)
        org = current_membership(request).organization_id
        docs = Document.objects.filter(organization_id=org, lead_id=lead_id).exclude(
            status=Document.Status.PENDING_UPLOAD
        )
        return Response(DocumentOut(docs.order_by("-created_at"), many=True).data)


def _doc(request: Request, pk: UUID) -> Document:
    org = current_membership(request).organization_id
    doc = Document.objects.filter(pk=pk, organization_id=org).first()
    if doc is None:
        raise NotFound()
    _visible_lead(request, doc.lead_id)
    return doc


class DocumentDetailView(APIView):
    permission_classes = [require_roles(*READERS)]

    @extend_schema(responses=DocumentOut)
    def get(self, request: Request, pk: UUID) -> Response:
        return Response(DocumentOut(_doc(request, pk)).data)


class DocumentDownloadView(APIView):
    """Link de download válido por 60 s. Cada pedido fica registrado."""

    permission_classes = [require_roles(*READERS)]

    @extend_schema(request=None, responses=DownloadOut)
    def post(self, request: Request, pk: UUID) -> Response:
        doc = _doc(request, pk)
        m = current_membership(request)
        url = _call(lambda: services.download_url(doc, m.user_id, client_ip(request._request)))
        return Response({"url": url, "expires_in": settings.DOCUMENT_DOWNLOAD_URL_SECONDS})


class UploadLinkView(APIView):
    """Gera o link de envio para o médico (vale 7 dias)."""

    permission_classes = [require_roles(*STAFF), AssistedOnly]

    @extend_schema(request=LinkIn, responses={201: LinkOut})
    def post(self, request: Request) -> Response:
        data = LinkIn(data=request.data)
        data.is_valid(raise_exception=True)
        m = current_membership(request)
        lead_id = data.validated_data["lead_id"]
        _visible_lead(request, lead_id)
        token, expires = _call(
            lambda: services.make_upload_link(m.organization_id, lead_id, m.user_id)
        )
        return Response(
            {"token": token, "path": f"/enviar#{token}", "expires_at": expires},
            status=status.HTTP_201_CREATED,
        )


class StaffUploadView(APIView):
    """Equipe anexando um documento recebido (POST /documents/upload/)."""

    permission_classes = [require_roles(*STAFF), AssistedOnly]

    @extend_schema(request=StaffStartUploadIn, responses={201: TicketOut})
    def post(self, request: Request) -> Response:
        data = StaffStartUploadIn(data=request.data)
        data.is_valid(raise_exception=True)
        fields = dict(data.validated_data)
        lead_id = fields.pop("lead_id")
        _visible_lead(request, lead_id)
        m = current_membership(request)
        ticket = _call(
            lambda: services.start_upload(
                organization_id=m.organization_id,
                lead_id=lead_id,
                channel=Document.Channel.PANEL,
                actor_id=m.user_id,
                ip=client_ip(request._request),
                **fields,
            )
        )
        return Response(TicketOut(_ticket(ticket)).data, status=status.HTTP_201_CREATED)


class StaffCompleteView(APIView):
    permission_classes = [require_roles(*STAFF), AssistedOnly]

    @extend_schema(request=None, responses=DocumentOut)
    def post(self, request: Request, pk: UUID) -> Response:
        m = current_membership(request)
        doc = Document.objects.filter(pk=pk, organization_id=m.organization_id).first()
        if doc is None:
            raise NotFound()
        done = _call(
            lambda: services.complete_upload(
                m.organization_id, doc.lead_id, pk, m.user_id, client_ip(request._request)
            )
        )
        return Response(DocumentOut(done).data)


# --- link do médico (sem login; o token vem depois do # na página) ----------------------


class _PublicView(APIView):
    authentication_classes: list[Any] = []
    permission_classes = [AllowAny, AssistedOnly]
    throttle_classes = [AnonRateThrottle]

    def link(self, token: str) -> tuple[UUID, UUID]:
        return _call(lambda: services.read_upload_link(token))


class PublicLinkView(_PublicView):
    @extend_schema(responses=PublicDocumentOut(many=True))
    def get(self, request: Request, token: str) -> Response:
        org, lead_id = self.link(token)
        summary = lead_summary(org, lead_id)
        first_name = summary.full_name.split()[0] if summary else ""
        docs = Document.objects.filter(organization_id=org, lead_id=lead_id).exclude(
            status=Document.Status.PENDING_UPLOAD
        )
        return Response(
            {
                "greeting_name": first_name,
                "kinds": [{"value": v, "label": label} for v, label in Document.Kind.choices],
                "max_mb": settings.DOCUMENT_MAX_BYTES // (1024 * 1024),
                "documents": PublicDocumentOut(docs.order_by("-created_at"), many=True).data,
            }
        )


class PublicUploadView(_PublicView):
    @extend_schema(request=StartUploadIn, responses={201: TicketOut})
    def post(self, request: Request, token: str) -> Response:
        org, lead_id = self.link(token)
        data = StartUploadIn(data=request.data)
        data.is_valid(raise_exception=True)
        ticket = _call(
            lambda: services.start_upload(
                organization_id=org,
                lead_id=lead_id,
                channel=Document.Channel.LINK,
                actor_id=None,
                ip=client_ip(request._request),
                **data.validated_data,
            )
        )
        return Response(TicketOut(_ticket(ticket)).data, status=status.HTTP_201_CREATED)


class PublicCompleteView(_PublicView):
    @extend_schema(request=None, responses=PublicDocumentOut)
    def post(self, request: Request, token: str, pk: UUID) -> Response:
        org, lead_id = self.link(token)
        doc = _call(
            lambda: services.complete_upload(org, lead_id, pk, None, client_ip(request._request))
        )
        return Response(PublicDocumentOut(doc).data)
