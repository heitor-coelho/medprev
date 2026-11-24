import uuid

from django.test import Client


def test_generates_request_id_when_missing(client: Client):
    response = client.get("/health/live/")
    uuid.UUID(response["X-Request-ID"])


def test_keeps_valid_incoming_request_id(client: Client):
    response = client.get("/health/live/", headers={"X-Request-ID": "abc12345-proxy"})
    assert response["X-Request-ID"] == "abc12345-proxy"


def test_replaces_malicious_request_id(client: Client):
    response = client.get("/health/live/", headers={"X-Request-ID": "x\nInjected: 1"})
    assert response["X-Request-ID"] != "x\nInjected: 1"
    uuid.UUID(response["X-Request-ID"])
