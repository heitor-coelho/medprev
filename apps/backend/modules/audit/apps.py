from django.apps import AppConfig


class AuditConfig(AppConfig):
    name = "modules.audit"
    label = "audit"

    def ready(self) -> None:
        from . import receivers  # noqa: F401  (conecta os sinais)
