from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

_DEFAULT_PORTS = {"smtp": 25, "submission": 587, "smtps": 465}


def mailer_from_url(url: str) -> dict[str, Any]:
    """Converte EMAIL_URL em uma entrada de settings.MAILERS."""
    parts = urlsplit(url)
    scheme = parts.scheme
    if scheme in {"console", "consolemail"}:
        return {"BACKEND": "django.core.mail.backends.console.EmailBackend"}
    if scheme == "locmem":
        return {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}
    if scheme not in _DEFAULT_PORTS:
        raise ValueError(f"EMAIL_URL com esquema não suportado: {scheme!r}")
    query = parse_qs(parts.query)
    options: dict[str, Any] = {
        "host": parts.hostname or "localhost",
        "port": parts.port or _DEFAULT_PORTS[scheme],
        "use_ssl": scheme == "smtps",
        "use_tls": scheme == "submission" or query.get("tls") == ["true"],
        "timeout": 10,
    }
    if parts.username:
        options["username"] = unquote(parts.username)
        options["password"] = unquote(parts.password or "")
    return {"BACKEND": "django.core.mail.backends.smtp.EmailBackend", "OPTIONS": options}
