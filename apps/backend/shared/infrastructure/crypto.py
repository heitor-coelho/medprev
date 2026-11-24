"""Criptografia de campo (Fernet/AES-128-CBC + HMAC) com rotação de chaves.

FIELD_ENCRYPTION_KEYS é uma lista: a primeira chave cifra; todas decifram.
Para rotacionar, coloque a chave nova na frente e reescreva os registros.
"""

from functools import lru_cache
from typing import Any

from cryptography.fernet import Fernet, MultiFernet
from django.conf import settings
from django.db import models


@lru_cache(maxsize=4)
def _cipher(keys: tuple[str, ...]) -> MultiFernet:
    if not keys:
        raise RuntimeError("FIELD_ENCRYPTION_KEYS não configurada")
    return MultiFernet([Fernet(k.encode()) for k in keys])


def cipher() -> MultiFernet:
    return _cipher(tuple(settings.FIELD_ENCRYPTION_KEYS))


def encrypt(value: str) -> str:
    return cipher().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    return cipher().decrypt(value.encode()).decode()


class EncryptedTextField(models.TextField):  # type: ignore[type-arg]
    """Texto cifrado no banco. Não suporta busca nem ordenação pelo conteúdo."""

    def get_prep_value(self, value: Any) -> Any:
        value = super().get_prep_value(value)
        if value in (None, ""):
            return value
        return encrypt(str(value))

    def from_db_value(self, value: str | None, expression: Any, connection: Any) -> str | None:
        if value in (None, ""):
            return value
        return decrypt(value)
