"""Logs estruturados em JSON com remoção de dados pessoais.

Regra do projeto: CPF, NIT/PIS, e-mail, telefone, tokens e segredos nunca
chegam ao destino de log. O filtro age sobre a mensagem final e sobre os
campos extras do registro.
"""

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

REDACTED = "[REDACTED]"

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9\-._~+/]+=*")),
    (
        "secret_kv",
        re.compile(
            r"(?i)\b(password|senha|token|secret|api[_-]?key|authorization)\b"
            r"(\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|\S+)"
        ),
    ),
    ("email", re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")),
    ("cpf", re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")),
    ("nit", re.compile(r"\b\d{3}\.?\d{5}\.?\d{2}-?\d\b")),
    (
        "phone",
        re.compile(r"(?<!\d)(?:\+?55\s?)?(?:\(?\d{2}\)?\s?)?9?\d{4}[\s\-]?\d{4}(?!\d)"),
    ),
]

_SENSITIVE_KEYS = {
    "password",
    "senha",
    "token",
    "secret",
    "authorization",
    "cpf",
    "email",
    "phone",
    "telefone",
    "whatsapp",
    "cnis",
    "nit",
    "document",
    "file_name",
}


def redact(text: str) -> str:
    for name, pattern in _PATTERNS:
        if name == "secret_kv":
            text = pattern.sub(lambda m: f"{m.group(1)}{m.group(2)}{REDACTED}", text)
        else:
            text = pattern.sub(REDACTED, text)
    return text


def _redact_value(key: str, value: Any) -> Any:
    if key.lower() in _SENSITIVE_KEYS:
        return REDACTED
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {k: _redact_value(str(k), v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_redact_value(key, v) for v in value]
    return value


def find_sensitive_keys(data: Any, prefix: str = "") -> list[str]:
    """Caminhos de chaves que indicam dado pessoal (ex.: "contato.email")."""
    found: list[str] = []
    if isinstance(data, dict):
        for key, value in data.items():
            path = f"{prefix}{key}"
            if str(key).lower() in _SENSITIVE_KEYS:
                found.append(path)
            found.extend(find_sensitive_keys(value, f"{path}."))
    elif isinstance(data, list | tuple):
        for item in data:
            found.extend(find_sensitive_keys(item, prefix))
    return found


def redact_mapping(data: dict[str, Any]) -> dict[str, Any]:
    """Versão sem dados pessoais de um dicionário (para auditoria e eventos)."""
    return {str(k): _redact_value(str(k), v) for k, v in data.items()}


_STANDARD_ATTRS = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys()) | {
    "message",
    "asctime",
    "correlation_id",
}


class RedactPiiFilter(logging.Filter):
    """Formata a mensagem, remove PII e limpa os campos extras."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = None
        for key, value in list(record.__dict__.items()):
            if key not in _STANDARD_ATTRS:
                setattr(record, key, _redact_value(key, value))
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", "-"),
        }
        for key, value in record.__dict__.items():
            if key not in _STANDARD_ATTRS:
                payload[key] = value
        if record.exc_info:
            payload["exc"] = redact(self.formatException(record.exc_info))
        return json.dumps(payload, default=str, ensure_ascii=False)
