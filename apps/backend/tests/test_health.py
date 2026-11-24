import pytest
from django.test import Client

from shared.infrastructure.health import views


def test_liveness_returns_ok(client: Client):
    response = client.get("/health/live/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.django_db
def test_readiness_ok_when_all_checks_pass(client: Client, monkeypatch):
    monkeypatch.setitem(views.CHECKS, "broker", lambda: None)
    response = client.get("/health/ready/")
    assert response.status_code == 200
    assert response.json()["checks"] == {"database": "ok", "cache": "ok", "broker": "ok"}


@pytest.mark.django_db
def test_readiness_returns_503_without_leaking_details(client: Client, monkeypatch):
    def broken() -> None:
        raise ConnectionError("amqp://user:supersecret@rabbit:5672 refused")

    monkeypatch.setitem(views.CHECKS, "broker", broken)
    response = client.get("/health/ready/")
    assert response.status_code == 503
    assert response.json()["checks"]["broker"] == "fail"
    assert "supersecret" not in response.content.decode()


def test_health_rejects_post(client: Client):
    assert client.post("/health/live/").status_code == 405
