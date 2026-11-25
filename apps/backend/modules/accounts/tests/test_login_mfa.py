import pyotp
import pytest
from django.test import Client

from conftest import PASSWORD, current_code
from modules.accounts.models import Membership, User
from modules.audit.models import AuditLog

LOGIN = "/api/v1/auth/login/"
VERIFY = "/api/v1/auth/mfa/verify/"
SETUP = "/api/v1/auth/mfa/setup/"
ME = "/api/v1/auth/me/"

pytestmark = pytest.mark.django_db


def _login(c: Client, email: str, password: str = PASSWORD):
    return c.post(LOGIN, {"email": email, "password": password}, content_type="application/json")


def test_password_alone_does_not_authenticate(make_org, make_member):
    m = make_member(make_org())
    c = Client()
    r = _login(c, m.user.email)
    assert r.status_code == 200
    assert r.json() == {"next": "mfa_verify"}
    assert c.get(ME).status_code == 403


def test_mfa_is_required_by_default():
    from config.settings import base

    assert base.MFA_REQUIRED is True


def test_login_without_mfa_when_disabled(make_org, make_member, settings):
    settings.MFA_REQUIRED = False
    m = make_member(make_org(), role=Membership.Role.ADMIN, mfa=False)
    c = Client()
    r = _login(c, m.user.email)
    assert r.json() == {"next": "done"}
    assert c.get(ME).json()["role"] == "ADMIN"
    log = AuditLog.objects.get(action="auth.login", actor_id=m.user_id)
    assert log.metadata["mfa"] is False
    wrong = Client()
    assert _login(wrong, m.user.email, "senha-errada").status_code == 401
    assert wrong.get(ME).status_code == 403


def test_full_login_with_totp(make_org, make_member):
    m = make_member(make_org(), role=Membership.Role.ADMIN)
    c = Client()
    _login(c, m.user.email.upper())  # e-mail sem diferenciar maiúsculas
    r = c.post(VERIFY, {"code": current_code(m.user)}, content_type="application/json")
    assert r.status_code == 200
    body = r.json()
    assert body["role"] == "ADMIN"
    assert body["active_organization_id"] == str(m.organization_id)
    assert c.get(ME).status_code == 200
    assert AuditLog.objects.filter(action="auth.login", actor_id=m.user_id).exists()


def test_totp_code_cannot_be_replayed(make_org, make_member):
    m = make_member(make_org())
    code = current_code(m.user)
    c1 = Client()
    _login(c1, m.user.email)
    assert c1.post(VERIFY, {"code": code}, content_type="application/json").status_code == 200
    c2 = Client()
    _login(c2, m.user.email)
    assert c2.post(VERIFY, {"code": code}, content_type="application/json").status_code == 401


def test_wrong_totp_is_rejected(make_org, make_member):
    m = make_member(make_org())
    c = Client()
    _login(c, m.user.email)
    wrong = "000000" if current_code(m.user) != "000000" else "111111"
    assert c.post(VERIFY, {"code": wrong}, content_type="application/json").status_code == 401
    assert c.get(ME).status_code == 403


def test_first_login_requires_mfa_setup(make_org, make_member):
    m = make_member(make_org(), mfa=False)
    c = Client()
    assert _login(c, m.user.email).json() == {"next": "mfa_setup"}
    setup = c.get(SETUP).json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/")
    code = pyotp.TOTP(setup["secret"]).now()
    assert c.post(VERIFY, {"code": code}, content_type="application/json").status_code == 200
    m.user.refresh_from_db()
    assert m.user.mfa_enabled
    assert AuditLog.objects.filter(action="auth.mfa_enabled", actor_id=m.user_id).exists()


def test_mfa_secret_is_encrypted_at_rest(make_org, make_member):
    from django.db import connection

    m = make_member(make_org())
    with connection.cursor() as cur:
        cur.execute("SELECT mfa_secret FROM accounts_user WHERE id = %s", [m.user_id.hex])
        row = cur.fetchone()
    if row is None:  # PostgreSQL guarda UUID nativo
        with connection.cursor() as cur:
            cur.execute("SELECT mfa_secret FROM accounts_user WHERE id = %s", [str(m.user_id)])
            row = cur.fetchone()
    assert row[0] != m.user.mfa_secret
    assert m.user.mfa_secret not in row[0]


def test_setup_is_refused_without_password_step():
    assert Client().get(SETUP).status_code == 401


def test_wrong_password_and_unknown_email_look_identical(make_org, make_member):
    m = make_member(make_org())
    r1 = _login(Client(), m.user.email, "senha-errada")
    r2 = _login(Client(), "ninguem@example.com", "senha-errada")
    assert r1.status_code == r2.status_code == 401
    assert r1.json() == r2.json()


def test_lockout_after_five_failures(make_org, make_member):
    m = make_member(make_org())
    for _ in range(5):
        assert _login(Client(), m.user.email, "errada").status_code == 401
    r = _login(Client(), m.user.email)  # senha correta, mas bloqueado
    assert r.status_code == 429
    assert AuditLog.objects.filter(action="auth.locked").exists()


def test_failed_login_audit_does_not_store_email(make_org, make_member):
    m = make_member(make_org())
    _login(Client(), m.user.email, "errada")
    log = AuditLog.objects.get(action="auth.login_failed")
    assert m.user.email not in str(log.entity_id)
    assert m.user.email not in str(log.metadata)


def test_inactive_user_cannot_login(make_org, make_member):
    m = make_member(make_org())
    User.objects.filter(pk=m.user_id).update(is_active=False)
    assert _login(Client(), m.user.email).status_code == 401


def test_login_requires_csrf(make_org, make_member):
    m = make_member(make_org())
    c = Client(enforce_csrf_checks=True)
    assert _login(c, m.user.email).status_code == 403
    c.get("/api/v1/auth/csrf/")
    token = c.cookies["csrftoken"].value
    r = c.post(
        LOGIN,
        {"email": m.user.email, "password": PASSWORD},
        content_type="application/json",
        headers={"X-CSRFToken": token},
    )
    assert r.status_code == 200


def test_logout_ends_session(make_org, make_member, client_for):
    m = make_member(make_org())
    c = client_for(m)
    assert c.post("/api/v1/auth/logout/").status_code == 204
    assert c.get(ME).status_code == 403
    assert AuditLog.objects.filter(action="auth.logout").exists()


def test_refresh_rotates_session_key(make_org, make_member, client_for):
    m = make_member(make_org())
    c = client_for(m)
    before = c.session.session_key
    assert c.post("/api/v1/auth/refresh/").status_code == 200
    assert c.session.session_key != before
    assert c.get(ME).status_code == 200
