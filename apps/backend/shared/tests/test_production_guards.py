"""Sprint 12: Sentry sem dados pessoais e Turnstile no formulário."""

import io
import json
from typing import Any
from urllib.error import URLError

import pytest

from shared.infrastructure import turnstile
from shared.infrastructure.observability import init_sentry, scrub


def test_sentry_event_loses_personal_data():
    event: dict[str, Any] = {
        "user": {"email": "medico@example.com", "ip_address": "200.1.2.3"},
        "server_name": "vm-oracle",
        "request": {
            "method": "POST",
            "url": "https://tetomed.com.br/api/v1/leads/?utm=x",
            "data": {"full_name": "Dra. Ana", "phone": "84999991234"},
            "cookies": {"sessionid": "abc"},
            "headers": {"Authorization": "Bearer xyz"},
            "query_string": "utm=x",
        },
        "exception": {
            "values": [
                {"type": "ValueError", "value": "falhou para medico@example.com (84) 99999-1234"}
            ]
        },
        "breadcrumbs": {"values": [{"message": "sql", "data": {"params": ["medico@example.com"]}}]},
        "extra": {"email": "medico@example.com", "lead_id": "123"},
    }
    clean = json.dumps(scrub(event))
    for leaked in (
        "medico@example.com",
        "99999-1234",
        "84999991234",
        "Dra. Ana",
        "abc",
        "xyz",
        "200.1.2.3",
        "vm-oracle",
        "utm=x",
    ):
        assert leaked not in clean
    assert '"method": "POST"' in clean
    assert "/api/v1/leads/" in clean


def test_sentry_is_off_without_dsn():
    assert init_sentry("", "test") is False


def test_turnstile_is_skipped_when_not_configured(settings):
    settings.TURNSTILE_SECRET_KEY = ""
    assert turnstile.verify("") is True


class _Response(io.BytesIO):
    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *args: object) -> None:
        return None


@pytest.mark.parametrize(
    ("reply", "expected"), [({"success": True}, True), ({"success": False}, False)]
)
def test_turnstile_uses_cloudflare_answer(settings, monkeypatch, reply, expected):
    settings.TURNSTILE_SECRET_KEY = "segredo"
    monkeypatch.setattr(
        turnstile, "urlopen", lambda *_a, **_k: _Response(json.dumps(reply).encode())
    )
    assert turnstile.verify("token", "1.2.3.4") is expected
    assert turnstile.verify("", "1.2.3.4") is False


def test_turnstile_outage_does_not_lose_the_request(settings, monkeypatch):
    settings.TURNSTILE_SECRET_KEY = "segredo"

    def down(*_a: object, **_k: object) -> None:
        raise URLError("fora do ar")

    monkeypatch.setattr(turnstile, "urlopen", down)
    assert turnstile.verify("token") is True
