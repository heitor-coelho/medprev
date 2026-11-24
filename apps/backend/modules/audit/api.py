from django.db.models import QuerySet
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.generics import ListAPIView
from rest_framework.pagination import CursorPagination

from modules.accounts.public import Role, current_membership, require_roles

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer[AuditLog]):
    class Meta:
        model = AuditLog
        fields = [
            "id",
            "at",
            "actor_id",
            "action",
            "entity_type",
            "entity_id",
            "ip",
            "correlation_id",
            "metadata",
        ]


class AuditPagination(CursorPagination):
    ordering = "-at"
    page_size = 50


@extend_schema(parameters=[OpenApiParameter("action", str, description="Filtra por ação")])
class AuditLogListView(ListAPIView[AuditLog]):
    """Trilha de auditoria da organização ativa (somente ADMIN)."""

    permission_classes = [require_roles(Role.ADMIN)]
    serializer_class = AuditLogSerializer
    pagination_class = AuditPagination

    def get_queryset(self) -> QuerySet[AuditLog]:
        org_id = current_membership(self.request).organization_id
        qs = AuditLog.objects.filter(organization_id=org_id)
        action = self.request.query_params.get("action")
        if action:
            qs = qs.filter(action=action)
        return qs
