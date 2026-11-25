"""Impressão digital (HMAC-SHA256) de dados pessoais, para busca e deduplicação
sem guardar o dado em claro. Trocar FINGERPRINT_KEY exige recalcular as colunas."""

import hashlib
import hmac
import re

from django.conf import settings


def _key() -> bytes:
    return str(getattr(settings, "FINGERPRINT_KEY", "") or settings.SECRET_KEY).encode()


def fingerprint(kind: str, value: str) -> str:
    return hmac.new(_key(), f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()


def normalize_email(email: str) -> str:
    return email.strip().lower()


def normalize_phone(phone: str) -> str:
    """Só dígitos, com DDI 55 quando vier no formato nacional (DDD + número)."""
    digits = re.sub(r"\D", "", phone)
    if len(digits) in (10, 11):
        digits = "55" + digits
    return digits
