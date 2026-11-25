from typing import Any
from uuid import UUID

from django.conf import settings
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from modules.accounts.public import Role, current_membership, require_roles

from . import services

READERS = (Role.ADMIN, Role.OPERATOR, Role.ANALYST)
PERIOD = OpenApiParameter("days", int, description="Últimos N dias (7 a 365; padrão 30).")


def _period(request: Request) -> tuple[Any, Any]:
    try:
        days = int(request.query_params.get("days", 30))
    except ValueError:
        days = 30
    return services.period(min(max(days, 7), 365))


class VisitIn(serializers.Serializer[dict[str, Any]]):
    path = serializers.CharField(max_length=500)
    utm_source = serializers.CharField(required=False, allow_blank=True, max_length=200)
    utm_campaign = serializers.CharField(required=False, allow_blank=True, max_length=200)
    referrer = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class VisitView(APIView):
    """Contador anônimo de visitas do site (sem cookie, sem IP guardado)."""

    authentication_classes: list[Any] = []
    permission_classes = [AllowAny]
    throttle_classes = [AnonRateThrottle]

    @extend_schema(request=VisitIn, responses={204: None})
    def post(self, request: Request) -> Response:
        org = getattr(settings, "PUBLIC_ORGANIZATION_ID", "")
        data = VisitIn(data=request.data)
        if org and data.is_valid():
            v = data.validated_data
            services.record_visit(
                UUID(str(org)),
                v["path"],
                v.get("utm_source", ""),
                v.get("utm_campaign", ""),
                v.get("referrer", ""),
                request.headers.get("User-Agent", ""),
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class _Report(APIView):
    permission_classes = [require_roles(*READERS)]

    def org(self, request: Request) -> Any:
        return current_membership(request).organization_id


class OverviewView(_Report):
    @extend_schema(parameters=[PERIOD], responses=dict)
    def get(self, request: Request) -> Response:
        return Response(services.overview(self.org(request), *_period(request)))


class AcquisitionView(_Report):
    @extend_schema(parameters=[PERIOD], responses=dict)
    def get(self, request: Request) -> Response:
        return Response(services.acquisition(self.org(request), *_period(request)))


class ConversionView(_Report):
    @extend_schema(parameters=[PERIOD], responses=dict)
    def get(self, request: Request) -> Response:
        return Response(services.conversion(self.org(request), *_period(request)))
