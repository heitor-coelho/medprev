"""Configuração comum a todos os ambientes.

Valores sensíveis vêm sempre de variáveis de ambiente (ver .env.example na raiz).
"""

from pathlib import Path

import environ
from celery.schedules import crontab

from shared.utilities.mail import mailer_from_url

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS: list[str] = env.list("DJANGO_ALLOWED_HOSTS", default=[])
CSRF_TRUSTED_ORIGINS: list[str] = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])

BRAND_NAME = env("BRAND_NAME", default="TetoMed")
PANEL_BASE_URL = env("PANEL_BASE_URL", default="http://localhost:3000")

# Chaves Fernet para criptografia de campo; a primeira cifra, todas decifram.
FIELD_ENCRYPTION_KEYS: list[str] = env.list("FIELD_ENCRYPTION_KEYS")
CLIENT_IP_HEADER: str | None = env("CLIENT_IP_HEADER", default=None)

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["modules.accounts.backends.EmailBackend"]
PASSWORD_RESET_TIMEOUT = 60 * 60

# E-mail (MAILERS do Django 6.1) a partir de EMAIL_URL:
#   console://  |  smtp://host:1025  |  submission://user:senha@smtp-relay.brevo.com:587
MAILERS = {"default": mailer_from_url(env("EMAIL_URL", default="console://"))}
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default=f"nao-responda@{BRAND_NAME.lower()}.com.br")

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
THIRD_PARTY_APPS = [
    "rest_framework",
    "drf_spectacular",
]
LOCAL_APPS = [
    "shared.infrastructure.outbox",
    "shared.infrastructure.idempotency",
    "modules.accounts",
    "modules.organizations",
    "modules.audit",
    "modules.consent",
    "modules.acquisition",
    "modules.crm",
    "modules.assessments",
    "modules.documents",
    "modules.communications",
    "modules.legal_workflow",
    "modules.market_intelligence",
    "modules.analytics",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "shared.utilities.correlation.CorrelationIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# Banco de dados: PostgreSQL 18 com pool de conexões do psycopg 3.
DATABASES = {
    "default": {
        **env.db("DATABASE_URL"),
        "ATOMIC_REQUESTS": False,
        "OPTIONS": {
            "pool": {"min_size": 2, "max_size": env.int("DB_POOL_MAX_SIZE", default=10)},
        },
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env("REDIS_URL"),
        "KEY_PREFIX": "medprev",
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.ScryptPasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Sessão por cookie HttpOnly + CSRF (ADR-006).
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 8
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"

# Content Security Policy nativa do Django 6.
SECURE_CSP = {
    "default-src": ["'self'"],
    "frame-ancestors": ["'none'"],
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.CursorPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "30/minute",
        "user": "600/minute",
        "auth": "10/minute",
        "lead_form": env("LEAD_FORM_RATE", default="10/hour"),
    },
    "EXCEPTION_HANDLER": "shared.infrastructure.api.exception_handler",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "MedPrev API",
    "DESCRIPTION": "API interna da plataforma (nome interno MedPrev).",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": "/api/v1",
    "ENUM_NAME_OVERRIDES": {
        "ConsentChannelEnum": "modules.consent.models.Channel",
        "CampaignChannelEnum": "modules.acquisition.models.Campaign.Channel",
        "AssessmentAnswerEnum": "modules.assessments.models.Answer",
    },
}

# Celery + RabbitMQ (ADR-003/004).
CELERY_BROKER_URL = env("CELERY_BROKER_URL")
CELERY_RESULT_BACKEND = None
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_TIME_LIMIT = 300
CELERY_TASK_SOFT_TIME_LIMIT = 240
CELERY_TASK_DEFAULT_QUEUE = "default"
CELERY_TASK_DEFAULT_QUEUE_TYPE = "quorum"
CELERY_BROKER_TRANSPORT_OPTIONS = {"confirm_publish": True}
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "outbox-relay": {
        "task": "outbox.relay",
        "schedule": env.float("OUTBOX_RELAY_INTERVAL_SECONDS", default=5.0),
        # Se o worker estiver atrasado, descarta execuções velhas em vez de acumular.
        "options": {"expires": 30},
    },
    "idempotency-purge": {"task": "idempotency.purge_expired", "schedule": 60 * 60},
    "communications-retry": {
        "task": "communications.retry_due",
        "schedule": 60.0,
        "options": {"expires": 50},
    },
    # Modo automático: resumo agregado para os ADMINs, segunda às 8h.
    "crm-weekly-summary": {
        "task": "crm.weekly_summary",
        "schedule": crontab(minute=0, hour=8, day_of_week=1),
    },
    "documents-scan-pending": {
        "task": "documents.scan_pending",
        "schedule": 60.0,
        "options": {"expires": 50},
    },
}

# Portas assíncronas (ADR-004): troque a implementação sem mexer nos módulos.
EVENT_PUBLISHER = "shared.infrastructure.celery_adapters.CeleryEventPublisher"
TASK_RUNNER = "shared.infrastructure.celery_adapters.CeleryTaskRunner"

# Outbox (ADR-003): backoff exponencial com jitter e descarte após N tentativas.
OUTBOX_BATCH_SIZE = env.int("OUTBOX_BATCH_SIZE", default=100)
OUTBOX_MAX_ATTEMPTS = env.int("OUTBOX_MAX_ATTEMPTS", default=10)
OUTBOX_BACKOFF_BASE_SECONDS = 5
OUTBOX_BACKOFF_MAX_SECONDS = 60 * 60

IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60

# Documentos (ADR-010): upload direto por URL assinada, antivírus antes de liberar.
DOCUMENT_STORAGE = "shared.infrastructure.storage.S3Storage"
DOCUMENT_SCANNER = "shared.infrastructure.antivirus.ClamdScanner"
STORAGE_ENDPOINT = env("STORAGE_ENDPOINT", default="")
STORAGE_PUBLIC_ENDPOINT = env("STORAGE_PUBLIC_ENDPOINT", default="")
STORAGE_BUCKET = env("STORAGE_BUCKET", default="medprev-documents")
STORAGE_REGION = env("STORAGE_REGION", default="us-east-1")
STORAGE_ACCESS_KEY = env("STORAGE_ACCESS_KEY", default="")
STORAGE_SECRET_KEY = env("STORAGE_SECRET_KEY", default="")
CLAMAV_HOST = env("CLAMAV_HOST", default="antivirus")
CLAMAV_PORT = env.int("CLAMAV_PORT", default=3310)
DOCUMENT_MAX_BYTES = 20 * 1024 * 1024
DOCUMENT_UPLOAD_URL_SECONDS = 10 * 60
DOCUMENT_DOWNLOAD_URL_SECONDS = 60
DOCUMENT_UPLOAD_LINK_DAYS = env.int("DOCUMENT_UPLOAD_LINK_DAYS", default=7)
# Modo de operação (seção 0 do HANDOFF): "auto" (padrão) ou "assisted".
OPERATION_MODE = env("OPERATION_MODE", default="auto")
PROTOCOL_PREFIX = env("PROTOCOL_PREFIX", default="TM")
# Só em desenvolvimento, quando o escritório ainda não foi cadastrado no painel.
LAW_FIRM_DEV_WHATSAPP = env("LAW_FIRM_DEV_WHATSAPP", default="")
LAW_FIRM_DEV_EMAILS = env.list("LAW_FIRM_DEV_EMAILS", default=[])

# Endereço público do site (links em e-mails e mensagens).
SITE_BASE_URL = env("SITE_BASE_URL", default=PANEL_BASE_URL)

# WhatsApp Business Platform (Cloud API oficial). Sem credenciais: enviador falso.
WHATSAPP_SENDER = env("WHATSAPP_SENDER", default="modules.communications.senders.FakeWhatsApp")
WHATSAPP_API_VERSION = env("WHATSAPP_API_VERSION", default="v23.0")
WHATSAPP_PHONE_NUMBER_ID = env("WHATSAPP_PHONE_NUMBER_ID", default="")
WHATSAPP_TOKEN = env("WHATSAPP_TOKEN", default="")
WHATSAPP_APP_SECRET = env("WHATSAPP_APP_SECRET", default="")
WHATSAPP_VERIFY_TOKEN = env("WHATSAPP_VERIFY_TOKEN", default="")
# código interno -> (nome do modelo aprovado na Meta, idioma)
WHATSAPP_TEMPLATES = {
    "request_received": (env("WA_TPL_REQUEST_RECEIVED", default="solicitacao_recebida"), "pt_BR"),
    "document_link": (env("WA_TPL_DOCUMENT_LINK", default="envio_documentos"), "pt_BR"),
}

# Guarda por 5 anos (prazo de restituição); confirmar a política com o escritório.
DOCUMENT_RETENTION_DAYS = env.int("DOCUMENT_RETENTION_DAYS", default=5 * 365)

# Formulário público do site (Sprint 5). A organização dona do site recebe os leads.
PUBLIC_ORGANIZATION_ID = env("PUBLIC_ORGANIZATION_ID", default="")
LEAD_FORM_MIN_SECONDS = env.int("LEAD_FORM_MIN_SECONDS", default=3)
# Verificação em duas etapas no painel. Ligada por padrão (o painel mostra dados pessoais).
MFA_REQUIRED = env.bool("MFA_REQUIRED", default=True)
# Sem advogado no painel, o ADMIN aprova os textos de autorização e assume a responsabilidade
# (fica registrado quem aprovou). Desligado por padrão: o padrão é o advogado aprovar.
CONSENT_ADMIN_CAN_APPROVE = env.bool("CONSENT_ADMIN_CAN_APPROVE", default=False)
# Cloudflare Turnstile no formulário público. Vazio = desligado (desenvolvimento).
TURNSTILE_SECRET_KEY = env("TURNSTILE_SECRET_KEY", default="")

# Erros no Sentry, sem dados pessoais (shared/infrastructure/observability.py).
SENTRY_DSN = env("SENTRY_DSN", default="")
SENTRY_ENVIRONMENT = env("SENTRY_ENVIRONMENT", default="development")
APP_RELEASE = env("APP_RELEASE", default="")
LEAD_FORM_MAX_AGE_SECONDS = 2 * 60 * 60

LOGGING_LEVEL = env("LOG_LEVEL", default="INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "redact_pii": {"()": "shared.utilities.logging.RedactPiiFilter"},
        "correlation": {"()": "shared.utilities.correlation.CorrelationIdFilter"},
    },
    "formatters": {
        "json": {"()": "shared.utilities.logging.JsonFormatter"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["correlation", "redact_pii"],
        },
    },
    "root": {"handlers": ["console"], "level": LOGGING_LEVEL},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
    },
}
