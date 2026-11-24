import re

import pytest
from django.core import mail
from django.test import Client

from modules.audit.models import AuditLog

pytestmark = pytest.mark.django_db


def _link_parts() -> tuple[str, str]:
    match = re.search(r"uid=([^&\s]+)&token=(\S+)", str(mail.outbox[0].body))
    assert match is not None
    return match.group(1), match.group(2)


RESET = "/api/v1/auth/password/reset/"
CONFIRM = "/api/v1/auth/password/reset/confirm/"


def test_reset_flow(make_org, make_member, django_capture_on_commit_callbacks):
    m = make_member(make_org())
    with django_capture_on_commit_callbacks(execute=True):
        r = Client().post(RESET, {"email": m.user.email}, content_type="application/json")
    assert r.status_code == 202
    assert len(mail.outbox) == 1
    uid, token = _link_parts()
    r = Client().post(
        CONFIRM,
        {"uid": uid, "token": token, "new_password": "Outra-senha-bem-forte-456"},
        content_type="application/json",
    )
    assert r.status_code == 204
    m.user.refresh_from_db()
    assert m.user.check_password("Outra-senha-bem-forte-456")
    # o mesmo link não funciona duas vezes
    r = Client().post(
        CONFIRM,
        {"uid": uid, "token": token, "new_password": "Mais-uma-senha-forte-789"},
        content_type="application/json",
    )
    assert r.status_code == 400


def test_reset_unknown_email_gives_same_answer(db, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        r = Client().post(RESET, {"email": "nao@existe.com"}, content_type="application/json")
    assert r.status_code == 202
    assert mail.outbox == []
    assert AuditLog.objects.filter(action="auth.password_reset_requested").exists()


def test_weak_password_is_rejected(make_org, make_member, django_capture_on_commit_callbacks):
    m = make_member(make_org())
    with django_capture_on_commit_callbacks(execute=True):
        Client().post(RESET, {"email": m.user.email}, content_type="application/json")
    uid, token = _link_parts()
    r = Client().post(
        CONFIRM,
        {"uid": uid, "token": token, "new_password": "123"},
        content_type="application/json",
    )
    assert r.status_code == 400


def test_invalid_token_is_rejected(make_org, make_member):
    m = make_member(make_org())
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode

    uid = urlsafe_base64_encode(force_bytes(m.user.pk))
    r = Client().post(
        CONFIRM,
        {"uid": uid, "token": "x-y", "new_password": "Outra-senha-bem-forte-456"},
        content_type="application/json",
    )
    assert r.status_code == 400
