"""Casos de uso de autenticação, MFA, senha e gestão de membros."""

import hashlib
import hmac
import time
from dataclasses import dataclass
from uuid import UUID

import pyotp
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from modules.audit.public import record
from shared.exceptions import DomainError, PermissionDeniedError
from shared.infrastructure.celery_adapters import enqueue_on_commit
from shared.infrastructure.request import client_ip

from .models import ACTIVE_MEMBERSHIP, Membership, User

ACCESS_LINK_EMAIL_TASK = "accounts.send_password_email"
MAX_FAILURES = 5
LOCK_SECONDS = 15 * 60
MFA_PENDING_SECONDS = 5 * 60
TOTP_STEP = 30

SESSION_PENDING_USER = "auth:pending_user"
SESSION_PENDING_AT = "auth:pending_at"
SESSION_ACTIVE_ORG = "auth:active_org"


class AuthenticationFailedError(DomainError):
    """Credenciais ou código inválidos. Mensagem genérica de propósito."""


class AccountLockedError(DomainError):
    pass


def email_fingerprint(email: str) -> str:
    """Identificador estável do e-mail para auditoria e rate limit, sem guardar o e-mail."""
    key = settings.SECRET_KEY.encode()
    return hmac.new(key, email.strip().lower().encode(), hashlib.sha256).hexdigest()[:32]


# ---------------------------------------------------------------- bloqueio
def _fail_keys(email: str, ip: str | None) -> list[str]:
    keys = [f"auth:fail:email:{email_fingerprint(email)}"]
    if ip:
        keys.append(f"auth:fail:ip:{hashlib.sha256(ip.encode()).hexdigest()[:32]}")
    return keys


def _is_locked(email: str, ip: str | None) -> bool:
    return any((cache.get(k) or 0) >= MAX_FAILURES for k in _fail_keys(email, ip))


def _register_failure(email: str, request: HttpRequest, reason: str) -> None:
    ip = client_ip(request)
    locked = False
    for key in _fail_keys(email, ip):
        cache.add(key, 0, LOCK_SECONDS)
        try:
            count = cache.incr(key)
        except ValueError:
            cache.set(key, 1, LOCK_SECONDS)
            count = 1
        locked = locked or count >= MAX_FAILURES
    record(
        "auth.login_failed",
        entity_type="email",
        entity_id=email_fingerprint(email),
        request=request,
        metadata={"reason": reason},
    )
    if locked:
        record(
            "auth.locked",
            entity_type="email",
            entity_id=email_fingerprint(email),
            request=request,
        )


def _clear_failures(email: str, request: HttpRequest) -> None:
    cache.delete_many(_fail_keys(email, client_ip(request)))


# ---------------------------------------------------------------- login em duas etapas
@dataclass(frozen=True, slots=True)
class LoginStep:
    next: str  # "mfa_verify" | "mfa_setup"


def start_login(request: HttpRequest, email: str, password: str) -> LoginStep:
    """Primeira etapa: senha. A sessão só é autenticada depois do MFA."""
    if _is_locked(email, client_ip(request)):
        record(
            "auth.login_blocked",
            entity_type="email",
            entity_id=email_fingerprint(email),
            request=request,
        )
        raise AccountLockedError("Muitas tentativas. Tente novamente em alguns minutos.")
    user = authenticate(request, username=email, password=password)
    if not isinstance(user, User) or not user.is_active:
        _register_failure(email, request, "credentials")
        raise AuthenticationFailedError("E-mail ou senha inválidos.")
    request.session.cycle_key()
    request.session[SESSION_PENDING_USER] = str(user.id)
    request.session[SESSION_PENDING_AT] = int(time.time())
    record(
        "auth.password_ok", actor_id=user.id, entity_type="user", entity_id=user.id, request=request
    )
    return LoginStep(next="mfa_verify" if user.mfa_enabled else "mfa_setup")


def pending_user(request: HttpRequest) -> User:
    user_id = request.session.get(SESSION_PENDING_USER)
    started = request.session.get(SESSION_PENDING_AT, 0)
    if not user_id or time.time() - started > MFA_PENDING_SECONDS:
        clear_pending(request)
        raise AuthenticationFailedError("Sessão de login expirada. Entre novamente.")
    user = User.objects.filter(pk=user_id, is_active=True).first()
    if user is None:
        clear_pending(request)
        raise AuthenticationFailedError("Sessão de login expirada. Entre novamente.")
    return user


def clear_pending(request: HttpRequest) -> None:
    request.session.pop(SESSION_PENDING_USER, None)
    request.session.pop(SESSION_PENDING_AT, None)


@dataclass(frozen=True, slots=True)
class MfaSetup:
    secret: str
    otpauth_uri: str


def begin_mfa_setup(user: User) -> MfaSetup:
    if user.mfa_enabled:
        raise DomainError("MFA já está ativo para este usuário.")
    if not user.mfa_secret:
        user.mfa_secret = pyotp.random_base32()
        user.save(update_fields=["mfa_secret"])
    uri = pyotp.TOTP(user.mfa_secret).provisioning_uri(
        name=user.email, issuer_name=settings.BRAND_NAME
    )
    return MfaSetup(secret=user.mfa_secret, otpauth_uri=uri)


def _matching_timestep(secret: str, code: str, now: float) -> int | None:
    if not (code.isdigit() and len(code) == 6):
        return None
    totp = pyotp.TOTP(secret)
    current = int(now // TOTP_STEP)
    for step in (current - 1, current, current + 1):
        if hmac.compare_digest(totp.at(step * TOTP_STEP), code):
            return step
    return None


def verify_mfa(request: HttpRequest, user: User, code: str) -> None:
    """Segunda etapa. Ativa o MFA na primeira verificação e bloqueia replay do código."""
    if _is_locked(user.email, client_ip(request)):
        raise AccountLockedError("Muitas tentativas. Tente novamente em alguns minutos.")
    if not user.mfa_secret:
        raise AuthenticationFailedError("Configure o MFA antes de continuar.")
    with transaction.atomic():
        locked_user = User.objects.select_for_update().get(pk=user.pk)
        step = _matching_timestep(locked_user.mfa_secret, code.strip(), time.time())
        last = locked_user.mfa_last_timestep
        if step is None or (last is not None and step <= last):
            _register_failure(user.email, request, "mfa")
            raise AuthenticationFailedError("Código inválido.")
        locked_user.mfa_last_timestep = step
        fields = ["mfa_last_timestep"]
        if not locked_user.mfa_enabled:
            locked_user.mfa_enabled_at = timezone.now()
            fields.append("mfa_enabled_at")
            record(
                "auth.mfa_enabled",
                actor_id=user.id,
                entity_type="user",
                entity_id=user.id,
                request=request,
            )
        locked_user.save(update_fields=fields)
    _clear_failures(user.email, request)


def default_membership(user: User) -> Membership | None:
    memberships = list(Membership.objects.filter(ACTIVE_MEMBERSHIP, user=user)[:2])
    return memberships[0] if len(memberships) == 1 else None


def active_membership(request: HttpRequest) -> Membership | None:
    user = request.user
    org_id = request.session.get(SESSION_ACTIVE_ORG)
    if not user.is_authenticated or not org_id:
        return None
    return (
        Membership.objects.select_related("organization")
        .filter(ACTIVE_MEMBERSHIP, user_id=user.pk, organization_id=org_id)
        .first()
    )


def switch_organization(request: HttpRequest, organization_id: UUID) -> Membership:
    membership = (
        Membership.objects.select_related("organization")
        .filter(ACTIVE_MEMBERSHIP, user_id=str(request.user.pk), organization_id=organization_id)
        .first()
    )
    if membership is None:
        raise PermissionDeniedError("Você não tem acesso a esta organização.")
    request.session[SESSION_ACTIVE_ORG] = str(organization_id)
    record(
        "auth.organization_switched",
        actor_id=membership.user_id,
        organization_id=membership.organization_id,
        entity_type="organization",
        entity_id=membership.organization_id,
        request=request,
    )
    return membership


# ---------------------------------------------------------------- senha
def request_password_reset(request: HttpRequest, email: str) -> None:
    """Sempre responde igual, exista ou não o e-mail (evita enumeração)."""
    user = User.objects.filter(email__iexact=email.strip(), is_active=True).first()
    record(
        "auth.password_reset_requested",
        actor_id=user.id if user else None,
        entity_type="email",
        entity_id=email_fingerprint(email),
        request=request,
        metadata={"known_user": user is not None},
    )
    if user is not None:
        send_password_link(user, purpose="reset")


def send_password_link(user: User, purpose: str) -> None:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    enqueue_on_commit(ACCESS_LINK_EMAIL_TASK, str(user.pk), uid, token, purpose)


def confirm_password_reset(request: HttpRequest, uid: str, token: str, new_password: str) -> None:
    try:
        user_id = force_str(urlsafe_base64_decode(uid))
        user = User.objects.get(pk=user_id, is_active=True)
    except (ValueError, TypeError, User.DoesNotExist) as exc:
        raise AuthenticationFailedError("Link inválido ou expirado.") from exc
    if not default_token_generator.check_token(user, token):
        raise AuthenticationFailedError("Link inválido ou expirado.")
    validate_password(new_password, user)
    user.set_password(new_password)
    user.save(update_fields=["password"])
    _clear_failures(user.email, request)
    record(
        "auth.password_reset_completed",
        actor_id=user.id,
        entity_type="user",
        entity_id=user.id,
        request=request,
    )


# ---------------------------------------------------------------- membros
def _admins_left(organization_id: UUID, excluding: UUID) -> int:
    return (
        Membership.objects.filter(
            ACTIVE_MEMBERSHIP, organization_id=organization_id, role=Membership.Role.ADMIN
        )
        .exclude(pk=excluding)
        .count()
    )


@transaction.atomic
def invite_member(
    request: HttpRequest, actor: Membership, email: str, name: str, role: str
) -> Membership:
    user = User.objects.filter(email__iexact=email.strip()).first()
    created = user is None
    if user is None:
        user = User.objects.create_user(email=email, name=name)
    membership, new = Membership.objects.get_or_create(
        user=user, organization_id=actor.organization_id, defaults={"role": role}
    )
    if not new:
        raise DomainError("Este usuário já faz parte da organização.")
    record(
        "membership.created",
        actor_id=actor.user_id,
        organization_id=actor.organization_id,
        entity_type="membership",
        entity_id=membership.id,
        request=request,
        metadata={"role": role, "new_user": created},
    )
    if created:
        send_password_link(user, purpose="invite")
    return membership


@transaction.atomic
def update_member(
    request: HttpRequest,
    actor: Membership,
    membership_id: UUID,
    role: str | None = None,
    is_active: bool | None = None,
) -> Membership:
    membership = (
        Membership.objects.select_for_update()
        .filter(pk=membership_id, organization_id=actor.organization_id)
        .first()
    )
    if membership is None:
        raise Membership.DoesNotExist
    losing_admin = membership.role == Membership.Role.ADMIN and (
        (role is not None and role != Membership.Role.ADMIN) or is_active is False
    )
    if losing_admin and _admins_left(actor.organization_id, membership.pk) == 0:
        raise DomainError("A organização precisa de pelo menos um administrador ativo.")
    changes: dict[str, object] = {}
    if role is not None and role != membership.role:
        changes["role"] = {"from": membership.role, "to": role}
        membership.role = role
    if is_active is not None and is_active != membership.is_active:
        changes["is_active"] = {"from": membership.is_active, "to": is_active}
        membership.is_active = is_active
    if changes:
        membership.save(update_fields=["role", "is_active", "updated_at"])
        record(
            "membership.updated",
            actor_id=actor.user_id,
            organization_id=actor.organization_id,
            entity_type="membership",
            entity_id=membership.id,
            request=request,
            metadata=changes,
        )
    return membership
