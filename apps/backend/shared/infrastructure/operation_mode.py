"""Modo de operação (seção 0 do HANDOFF).

- "auto" (padrão): o sistema capta, grava com protocolo, leva o médico ao
  WhatsApp do escritório e avisa por e-mail, sem ninguém operando. O CRM manual,
  questionário, documentos, casos e mensagens ao médico ficam desligados.
- "assisted": tudo o que foi construído para uma equipe de atendimento.

Desligar não apaga nada: as rotas de escrita desses recursos respondem 404.
"""

from typing import Any

from django.conf import settings
from rest_framework.exceptions import NotFound
from rest_framework.permissions import BasePermission

AUTO = "auto"
ASSISTED = "assisted"


def mode() -> str:
    value = str(getattr(settings, "OPERATION_MODE", AUTO)).lower()
    return value if value in (AUTO, ASSISTED) else AUTO


def is_auto() -> bool:
    return mode() == AUTO


class AssistedOnly(BasePermission):
    """Recurso de atendimento manual: some (404) no modo automático."""

    def has_permission(self, request: Any, view: Any) -> bool:
        if is_auto():
            raise NotFound("Recurso desligado no modo automático.")
        return True


class AssistedOnlyForWrites(AssistedOnly):
    """Leitura liberada; escrita some (404) no modo automático."""

    SAFE = ("GET", "HEAD", "OPTIONS")

    def has_permission(self, request: Any, view: Any) -> bool:
        if request.method in self.SAFE:
            return True
        return super().has_permission(request, view)
