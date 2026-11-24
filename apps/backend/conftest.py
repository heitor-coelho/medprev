import time
from collections.abc import Callable
from typing import Any

import pyotp
import pytest
from django.core.cache import cache
from django.test import Client

from modules.accounts.models import Membership, User
from modules.accounts.services import SESSION_ACTIVE_ORG
from modules.organizations.models import Organization

PASSWORD = "Senha-de-teste-forte-123"


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()


@pytest.fixture
def make_org(db: Any) -> Callable[..., Organization]:
    def _make(name: str = "Operação", type: str = Organization.Type.OPERATOR) -> Organization:
        return Organization.objects.create(name=name, type=type)

    return _make


@pytest.fixture
def make_member(db: Any) -> Callable[..., Membership]:
    counter = {"n": 0}

    def _make(
        org: Organization,
        role: str = Membership.Role.OPERATOR,
        email: str | None = None,
        mfa: bool = True,
    ) -> Membership:
        counter["n"] += 1
        user = User.objects.create_user(
            email=email or f"pessoa{counter['n']}@example.com",
            password=PASSWORD,
            name=f"Pessoa {counter['n']}",
        )
        if mfa:
            user.mfa_secret = pyotp.random_base32()
            from django.utils import timezone

            user.mfa_enabled_at = timezone.now()
            user.save()
        return Membership.objects.create(user=user, organization=org, role=role)

    return _make


@pytest.fixture
def client_for() -> Callable[[Membership], Client]:
    """Cliente já autenticado (após MFA) com a organização ativa na sessão."""

    def _client(membership: Membership) -> Client:
        c = Client()
        c.force_login(membership.user, backend="modules.accounts.backends.EmailBackend")
        session = c.session
        session[SESSION_ACTIVE_ORG] = str(membership.organization_id)
        session.save()
        return c

    return _client


def current_code(user: User, offset_steps: int = 0) -> str:
    return pyotp.TOTP(user.mfa_secret).at(time.time() + offset_steps * 30)
