import hashlib
import json
import re
from collections.abc import Callable
from datetime import timedelta
from functools import wraps
from typing import Any

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from .models import IdempotencyRecord

HEADER = "Idempotency-Key"
REPLAY_HEADER = "Idempotent-Replayed"
# Pelo menos 16 caracteres: a chave deve ser aleatória (UUID), já que em
# rotas públicas ela é o que separa um cliente anônimo do outro.
_VALID_KEY = re.compile(r"^[A-Za-z0-9_-]{16,128}$")

View = Callable[..., Response]


def _scope(request: Request) -> str:
    user = getattr(request, "user", None)
    owner = str(user.pk) if user is not None and user.is_authenticated else "anon"
    return f"{request.method}:{request.path}:{owner}"[:255]


def _error(detail: str, code: int) -> Response:
    return Response({"detail": detail}, status=code)


def idempotent(view: View) -> View:
    """Decorator para métodos de APIView (post/put/patch). O cabeçalho é opcional."""

    @wraps(view)
    def wrapper(self: Any, request: Request, *args: Any, **kwargs: Any) -> Response:
        key = request.headers.get(HEADER)
        if key is None:
            return view(self, request, *args, **kwargs)
        if not _VALID_KEY.fullmatch(key):
            return _error(
                "Idempotency-Key inválida: use de 16 a 128 caracteres (letras, números, - e _).",
                status.HTTP_400_BAD_REQUEST,
            )

        scope = _scope(request)
        fingerprint = hashlib.sha256(request.body).hexdigest()
        now = timezone.now()
        IdempotencyRecord.objects.filter(scope=scope, key=key, expires_at__lte=now).delete()
        try:
            with transaction.atomic():
                record = IdempotencyRecord.objects.create(
                    scope=scope,
                    key=key,
                    request_hash=fingerprint,
                    expires_at=now + timedelta(seconds=settings.IDEMPOTENCY_TTL_SECONDS),
                )
        except IntegrityError:
            return _replay(scope, key, fingerprint)

        try:
            response = view(self, request, *args, **kwargs)
        except Exception:
            record.delete()  # deixa o cliente tentar de novo com a mesma chave
            raise
        if response.status_code >= 500 or not hasattr(response, "data"):
            record.delete()
            return response
        record.status_code = response.status_code
        record.response_body = json.dumps(response.data, cls=DjangoJSONEncoder)
        record.save(update_fields=["status_code", "response_body"])
        return response

    return wrapper


def _replay(scope: str, key: str, fingerprint: str) -> Response:
    existing = IdempotencyRecord.objects.filter(scope=scope, key=key).first()
    if existing is None:  # expirou e foi removido entre uma consulta e outra
        return _error("Tente novamente.", status.HTTP_409_CONFLICT)
    if existing.request_hash != fingerprint:
        return _error(
            "Esta Idempotency-Key já foi usada com outro conteúdo.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if existing.status_code is None:
        return _error("Requisição com esta chave ainda em andamento.", status.HTTP_409_CONFLICT)
    response = Response(json.loads(existing.response_body or "null"), status=existing.status_code)
    response[REPLAY_HEADER] = "true"
    return response
