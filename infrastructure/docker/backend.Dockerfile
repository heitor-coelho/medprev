# syntax=docker/dockerfile:1.7
# Imagem multi-arch (amd64 + arm64/Oracle Ampere). Em produção, fixar por digest (Renovate).
FROM python:3.15-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
WORKDIR /app

FROM base AS deps
COPY apps/backend/pyproject.toml apps/backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project

FROM base AS dev
COPY apps/backend/pyproject.toml apps/backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-install-project
ENV PATH="/app/.venv/bin:$PATH"
COPY apps/backend/ ./

FROM base AS production
RUN groupadd --system app && useradd --system --gid app --home /app app
COPY --from=deps /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" DJANGO_SETTINGS_MODULE=config.settings.production
COPY --chown=app:app apps/backend/ ./
# Valores descartáveis só para o collectstatic (a chave é gerada na hora e jogada fora).
RUN FIELD_ENCRYPTION_KEYS="$(python -c 'import base64,os;print(base64.urlsafe_b64encode(os.urandom(32)).decode())')" \
    DJANGO_SECRET_KEY=build DATABASE_URL=sqlite:// REDIS_URL=redis://x CELERY_BROKER_URL=memory:// \
    python manage.py collectstatic --noinput
USER app
EXPOSE 8000
CMD ["gunicorn", "config.asgi:application", "-k", "uvicorn.workers.UvicornWorker", "-b", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-"]
