import importlib
import os

import pytest


@pytest.fixture
def production_settings(monkeypatch):
    monkeypatch.setenv("DJANGO_SECRET_KEY", "x" * 50)
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@db:5432/medprev")
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    monkeypatch.setenv("CELERY_BROKER_URL", "amqp://u:p@rabbitmq:5672//")
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "api.example.com")
    import config.settings.production as prod

    return importlib.reload(prod)


def test_production_is_hardened(production_settings):
    s = production_settings
    assert s.DEBUG is False
    assert s.SESSION_COOKIE_SECURE
    assert s.CSRF_COOKIE_SECURE
    assert s.SESSION_COOKIE_HTTPONLY
    assert s.SECURE_SSL_REDIRECT
    assert s.SECURE_HSTS_SECONDS >= 31536000
    assert s.X_FRAME_OPTIONS == "DENY"
    assert "django.middleware.csp.ContentSecurityPolicyMiddleware" in s.MIDDLEWARE
    assert s.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"] == [
        "rest_framework.permissions.IsAuthenticated"
    ]


def test_secret_key_is_required(monkeypatch):
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    import environ

    with pytest.raises(environ.ImproperlyConfigured):
        environ.Env()("DJANGO_SECRET_KEY")
    assert os.environ.get("DJANGO_SECRET_KEY") is None
