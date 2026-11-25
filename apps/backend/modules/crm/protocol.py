"""Código de protocolo do lead (ex.: TM-7K4QX).

Curto para ditar ao telefone, sem caracteres que se confundem (0/O, 1/I/L),
gerado com `secrets`. 31^5 ≈ 28 milhões de combinações por prefixo; colisão
é tratada tentando de novo.
"""

import secrets
from collections.abc import Callable

from django.conf import settings

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
LENGTH = 5
MAX_TRIES = 10


def new_code() -> str:
    code = "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))
    return f"{settings.PROTOCOL_PREFIX}-{code}"


def unique_code(exists: Callable[[str], bool]) -> str:
    for _ in range(MAX_TRIES):
        code = new_code()
        if not exists(code):
            return code
    raise RuntimeError("Não foi possível gerar um protocolo único.")
