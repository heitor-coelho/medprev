"""Sentry para erros, sem dados pessoais.

Só liga com `SENTRY_DSN`. Nada de corpo de requisição, cookies, cabeçalhos,
usuário, variáveis locais ou query string; o que sobra passa pela mesma remoção
de PII dos logs (e-mail, telefone, CPF, NIT, tokens).
"""

from typing import Any, cast

from shared.utilities.logging import redact_mapping

_REQUEST_KEEP = ("method", "url")


def scrub(event: dict[str, Any], _hint: dict[str, Any] | None = None) -> dict[str, Any]:
    event.pop("user", None)
    event.pop("server_name", None)
    request = event.get("request")
    if isinstance(request, dict):
        kept = {k: request[k] for k in _REQUEST_KEEP if k in request}
        if isinstance(kept.get("url"), str):
            kept["url"] = kept["url"].split("?", 1)[0]
        event["request"] = kept
    for crumb in (event.get("breadcrumbs") or {}).get("values", []) or []:
        if isinstance(crumb, dict):
            crumb.pop("data", None)
    return redact_mapping(event)


def scrub_breadcrumb(crumb: dict[str, Any], _hint: dict[str, Any] | None = None) -> dict[str, Any]:
    crumb.pop("data", None)
    return redact_mapping(crumb)


def init_sentry(dsn: str, environment: str, release: str = "") -> bool:
    if not dsn:
        return False
    import sentry_sdk
    from sentry_sdk.integrations.celery import CeleryIntegration
    from sentry_sdk.integrations.django import DjangoIntegration

    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        release=release or None,
        # SDK 3: coleta controlada aqui; o resto ainda passa por `scrub`.
        data_collection={
            "user_info": False,
            "http_bodies": [],
            "stack_frame_variables": False,
            "database_query_data": False,
        },
        max_request_body_size="never",
        traces_sample_rate=0.0,
        integrations=[DjangoIntegration(), CeleryIntegration()],
        before_send=cast(Any, scrub),
        before_breadcrumb=cast(Any, scrub_breadcrumb),
    )
    return True
