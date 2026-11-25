from shared.infrastructure.observability import init_sentry

from .base import *

DEBUG = False
CONSENT_PREVIEW_DRAFTS = False

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
# Health checks internos (Docker e deploy.sh) chamam http://localhost:8000 sem passar pelo Caddy.
SECURE_REDIRECT_EXEMPT = [r"^health/"]
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "localhost", "127.0.0.1"]

# Cookies de sessão do painel válidos só no subdomínio do painel/API.
SESSION_COOKIE_DOMAIN = env("SESSION_COOKIE_DOMAIN", default=None)
CSRF_COOKIE_DOMAIN = env("CSRF_COOKIE_DOMAIN", default=None)

# Atrás do Caddy e da Cloudflare: o IP real vem no cabeçalho da Cloudflare.
CLIENT_IP_HEADER = env("CLIENT_IP_HEADER", default="HTTP_CF_CONNECTING_IP")

init_sentry(SENTRY_DSN, env("SENTRY_ENVIRONMENT", default="production"), APP_RELEASE)

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
