import json
import logging

import pytest

from shared.utilities.logging import REDACTED, JsonFormatter, RedactPiiFilter, redact


@pytest.mark.parametrize(
    "sensitive",
    [
        "123.456.789-09",
        "12345678909",
        "medico.teste@example.com",
        "(11) 98765-4321",
        "+55 11 987654321",
        "120.12345.67-8",
        "Bearer eyJhbGciOiJIUzI1NiJ9.abc.def",
    ],
)
def test_redact_removes_personal_data(sensitive: str):
    assert sensitive not in redact(f"valor: {sensitive} fim")


def test_redact_masks_secret_key_values():
    out = redact("login falhou password=hunter2 token: abc123")
    assert "hunter2" not in out
    assert "abc123" not in out


def test_redact_keeps_harmless_text():
    assert redact("lead movido para Em atendimento") == "lead movido para Em atendimento"


def _emit(message: str, *args, **extra) -> dict:
    record = logging.LogRecord("t", logging.INFO, __file__, 1, message, args, None)
    for key, value in extra.items():
        setattr(record, key, value)
    RedactPiiFilter().filter(record)
    return json.loads(JsonFormatter().format(record))


def test_filter_redacts_formatted_args_and_extras():
    out = _emit("lead %s criado", "medico.teste@example.com", cpf="12345678909", stage="new")
    assert "example.com" not in out["msg"]
    assert out["cpf"] == REDACTED
    assert out["stage"] == "new"


def test_filter_redacts_nested_extras():
    out = _emit("evento", payload={"telefone": "11987654321", "obs": "cpf 123.456.789-09"})
    assert out["payload"]["telefone"] == REDACTED
    assert "123.456.789-09" not in out["payload"]["obs"]
