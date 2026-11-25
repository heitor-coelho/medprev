"""Configuração de testes: roda sem PostgreSQL, Redis ou RabbitMQ.

Testes de integração que precisam dos serviços reais usam o marcador
`integration` e rodam no CI com os containers de serviço.
"""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-not-secret")
os.environ.setdefault("DATABASE_URL", "sqlite://:memory:")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")
os.environ.setdefault("CELERY_BROKER_URL", "memory://")
# Chave só para testes (gerada com Fernet.generate_key()).
os.environ.setdefault("FIELD_ENCRYPTION_KEYS", "yMG0Qcx8CnYUTzWnUxu8l7Q7AqTDJ6b0kJ5H5dPRf6I=")

from .base import *

if env("DATABASE_URL").startswith("sqlite"):
    DATABASES["default"].pop("OPTIONS", None)

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CELERY_TASK_ALWAYS_EAGER = True
LOGGING_LEVEL = "WARNING"
MIDDLEWARE = [m for m in MIDDLEWARE if "whitenoise" not in m]
# Testes antigos cobrem o modo assistido; os do modo automático ligam "auto" no próprio teste.
OPERATION_MODE = "assisted"
DOCUMENT_STORAGE = "shared.infrastructure.storage.MemoryStorage"
DOCUMENT_SCANNER = "shared.infrastructure.antivirus.FakeScanner"
