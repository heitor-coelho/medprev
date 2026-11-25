import uuid
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory
from rest_framework.views import APIView

from shared.infrastructure.idempotency.decorators import REPLAY_HEADER, idempotent
from shared.infrastructure.idempotency.models import IdempotencyRecord
from shared.infrastructure.idempotency.tasks import purge_expired

pytestmark = pytest.mark.django_db


class CreateView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []
    calls = 0
    fail_with: int | None = None

    @idempotent
    def post(self, request: Request) -> Response:
        CreateView.calls += 1
        if CreateView.fail_with:
            return Response({"detail": "erro"}, status=CreateView.fail_with)
        data: dict[str, object] = request.data  # type: ignore[assignment]
        return Response({"n": CreateView.calls, "nome": data.get("nome")}, status=201)


@pytest.fixture(autouse=True)
def _reset_view():
    CreateView.calls = 0
    CreateView.fail_with = None


def post(body: dict[str, object], key: str | None = None) -> Response:
    headers = {"HTTP_IDEMPOTENCY_KEY": key} if key is not None else {}
    request = APIRequestFactory().post("/api/v1/leads/", body, format="json", **headers)
    response: Response = CreateView.as_view()(request)
    return response


def test_same_key_and_body_returns_stored_response_without_running_again():
    key = str(uuid.uuid4())
    first = post({"nome": "Ana"}, key)
    second = post({"nome": "Ana"}, key)
    assert first.status_code == second.status_code == 201
    assert second.data == {"n": 1, "nome": "Ana"}
    assert second[REPLAY_HEADER] == "true"
    assert CreateView.calls == 1


def test_same_key_with_different_body_is_rejected():
    key = str(uuid.uuid4())
    post({"nome": "Ana"}, key)
    response = post({"nome": "Bia"}, key)
    assert response.status_code == 422
    assert CreateView.calls == 1


def test_without_key_every_request_runs():
    post({"nome": "Ana"})
    post({"nome": "Ana"})
    assert CreateView.calls == 2
    assert not IdempotencyRecord.objects.exists()


@pytest.mark.parametrize("key", ["curta", "tem espaço e é longa demais?", "x" * 129])
def test_invalid_key_is_rejected(key):
    assert post({"nome": "Ana"}, key).status_code == 400
    assert CreateView.calls == 0


def test_request_in_progress_returns_conflict():
    key = str(uuid.uuid4())
    post({"nome": "Ana"}, key)
    IdempotencyRecord.objects.filter(key=key).update(status_code=None)
    assert post({"nome": "Ana"}, key).status_code == 409


def test_server_error_is_not_stored_so_client_can_retry():
    key = str(uuid.uuid4())
    CreateView.fail_with = 503
    assert post({"nome": "Ana"}, key).status_code == 503
    CreateView.fail_with = None
    assert post({"nome": "Ana"}, key).status_code == 201
    assert CreateView.calls == 2


def test_expired_key_is_processed_again_and_purged():
    key = str(uuid.uuid4())
    post({"nome": "Ana"}, key)
    IdempotencyRecord.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert post({"nome": "Bia"}, key).status_code == 201  # chave expirada vale como nova
    assert CreateView.calls == 2

    IdempotencyRecord.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert purge_expired() == 1
    assert not IdempotencyRecord.objects.exists()


def test_stored_response_is_encrypted_at_rest():
    key = str(uuid.uuid4())
    post({"nome": "Ana Pereira"}, key)
    with connection.cursor() as cur:
        cur.execute("SELECT response_body FROM idempotency_idempotencyrecord")
        (raw,) = cur.fetchone()
    assert "Ana Pereira" not in raw
