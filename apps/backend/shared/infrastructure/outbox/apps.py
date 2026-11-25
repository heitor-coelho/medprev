from django.apps import AppConfig
from django.utils.module_loading import autodiscover_modules


class OutboxConfig(AppConfig):
    name = "shared.infrastructure.outbox"
    label = "outbox"

    def ready(self) -> None:
        # Registra os consumidores declarados em `<app>/handlers.py`.
        autodiscover_modules("handlers")
