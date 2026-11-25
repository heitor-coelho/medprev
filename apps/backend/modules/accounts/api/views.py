from typing import Any, cast
from uuid import UUID

from django.conf import settings
from django.contrib.auth import login, logout
from django.core.exceptions import ValidationError
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from modules.audit.public import record
from shared.infrastructure.operation_mode import mode

from .. import services
from ..models import ACTIVE_MEMBERSHIP, Membership, User
from ..permissions import Role, current_membership, require_roles
from . import serializers as s


def _me_payload(request: Request, user: User | None = None) -> dict[str, Any]:
    user = user or cast(User, request.user)
    memberships = Membership.objects.select_related("organization").filter(
        ACTIVE_MEMBERSHIP, user=user
    )
    active = services.active_membership(request._request)
    return {
        "user": s.MeSerializer(user).data,
        "memberships": s.MembershipSummarySerializer(memberships, many=True).data,
        "active_organization_id": str(active.organization_id) if active else None,
        "role": active.role if active else None,
        "session_expires_at": request.session.get_expiry_date().isoformat(),
        "operation_mode": mode(),
        "consent_admin_can_approve": settings.CONSENT_ADMIN_CAN_APPROVE,
    }


def _finish_login(request: Request, user: User, *, mfa: bool) -> None:
    django_request = request._request
    login(django_request, user, backend="modules.accounts.backends.EmailBackend")
    membership = services.default_membership(user)
    if membership is not None:
        django_request.session[services.SESSION_ACTIVE_ORG] = str(membership.organization_id)
    record(
        "auth.login",
        actor_id=user.id,
        organization_id=membership.organization_id if membership else None,
        entity_type="user",
        entity_id=user.id,
        request=django_request,
        metadata={"mfa": mfa},
    )


class PublicAuthView(APIView):
    """Endpoints antes do login: CSRF obrigatório e limite de taxa próprio."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    @method_decorator(csrf_protect)
    def dispatch(self, request: Any, *args: Any, **kwargs: Any) -> Any:
        return super().dispatch(request, *args, **kwargs)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses={204: None})
    def get(self, request: Request) -> Response:
        return Response(status=status.HTTP_204_NO_CONTENT)


class LoginView(PublicAuthView):
    @extend_schema(request=s.LoginSerializer, responses=s.LoginResponseSerializer)
    def post(self, request: Request) -> Response:
        data = s.LoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            step = services.start_login(
                request._request, data.validated_data["email"], data.validated_data["password"]
            )
        except services.AccountLockedError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_429_TOO_MANY_REQUESTS)
        except services.AuthenticationFailedError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_401_UNAUTHORIZED)
        if not settings.MFA_REQUIRED:
            # Verificação em duas etapas desligada (padrão só em desenvolvimento).
            user = services.pending_user(request._request)
            services.clear_pending(request._request)
            _finish_login(request, user, mfa=False)
            return Response({"next": "done"})
        return Response({"next": step.next})


class MfaSetupView(PublicAuthView):
    @extend_schema(responses=s.MfaSetupResponseSerializer)
    def get(self, request: Request) -> Response:
        try:
            user = services.pending_user(request._request)
            setup = services.begin_mfa_setup(user)
        except services.AuthenticationFailedError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_401_UNAUTHORIZED)
        return Response({"secret": setup.secret, "otpauth_uri": setup.otpauth_uri})


class MfaVerifyView(PublicAuthView):
    @extend_schema(request=s.MfaCodeSerializer, responses=s.MePayloadSerializer)
    def post(self, request: Request) -> Response:
        data = s.MfaCodeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        django_request = request._request
        try:
            user = services.pending_user(django_request)
            services.verify_mfa(django_request, user, data.validated_data["code"])
        except services.AccountLockedError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_429_TOO_MANY_REQUESTS)
        except services.AuthenticationFailedError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_401_UNAUTHORIZED)
        services.clear_pending(django_request)
        _finish_login(request, user, mfa=True)
        return Response(_me_payload(request, user))


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request) -> Response:
        record(
            "auth.logout",
            actor_id=request.user.pk,
            entity_type="user",
            entity_id=str(request.user.pk),
            request=request._request,
        )
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RefreshView(APIView):
    """Renova a sessão: troca o identificador e reinicia o prazo de expiração."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses=s.SessionExpirySerializer)
    def post(self, request: Request) -> Response:
        request.session.cycle_key()
        request.session.set_expiry(None)
        return Response({"session_expires_at": request.session.get_expiry_date().isoformat()})


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=s.MePayloadSerializer)
    def get(self, request: Request) -> Response:
        return Response(_me_payload(request))


class SwitchOrganizationView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=s.SwitchOrganizationSerializer, responses=s.MePayloadSerializer)
    def post(self, request: Request) -> Response:
        data = s.SwitchOrganizationSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.switch_organization(request._request, data.validated_data["organization_id"])
        return Response(_me_payload(request))


class PasswordResetRequestView(PublicAuthView):
    @extend_schema(request=s.PasswordResetRequestSerializer, responses={202: None})
    def post(self, request: Request) -> Response:
        data = s.PasswordResetRequestSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.request_password_reset(request._request, data.validated_data["email"])
        return Response(status=status.HTTP_202_ACCEPTED)


class PasswordResetConfirmView(PublicAuthView):
    @extend_schema(request=s.PasswordResetConfirmSerializer, responses={204: None})
    def post(self, request: Request) -> Response:
        data = s.PasswordResetConfirmSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            services.confirm_password_reset(request._request, **data.validated_data)
        except services.AuthenticationFailedError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except ValidationError as exc:
            return Response({"new_password": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MembersView(APIView):
    permission_classes = [require_roles(Role.ADMIN)]

    @extend_schema(responses=s.MemberSerializer(many=True))
    def get(self, request: Request) -> Response:
        membership = current_membership(request)
        members = (
            Membership.objects.select_related("user")
            .filter(organization_id=membership.organization_id)
            .order_by("user__name")
        )
        return Response(s.MemberSerializer(members, many=True).data)

    @extend_schema(request=s.InviteMemberSerializer, responses={201: s.MemberSerializer})
    def post(self, request: Request) -> Response:
        data = s.InviteMemberSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        created = services.invite_member(
            request._request, current_membership(request), **data.validated_data
        )
        return Response(s.MemberSerializer(created).data, status=status.HTTP_201_CREATED)


class MemberDetailView(APIView):
    permission_classes = [require_roles(Role.ADMIN)]

    @extend_schema(request=s.UpdateMemberSerializer, responses=s.MemberSerializer)
    def patch(self, request: Request, membership_id: UUID) -> Response:
        data = s.UpdateMemberSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            updated = services.update_member(
                request._request,
                current_membership(request),
                membership_id,
                **data.validated_data,
            )
        except Membership.DoesNotExist as exc:
            raise NotFound from exc
        return Response(s.MemberSerializer(updated).data)
