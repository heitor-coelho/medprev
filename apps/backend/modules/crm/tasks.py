from uuid import UUID

from celery import shared_task
from django.conf import settings

from shared.infrastructure.operation_mode import is_auto

from .automation import send_weekly_summary


@shared_task(
    name="crm.weekly_summary",
    ignore_result=True,
    autoretry_for=(OSError,),
    retry_backoff=True,
    max_retries=5,
)
def weekly_summary() -> bool:
    """Segunda de manhã: números agregados da semana para os ADMINs."""
    org = getattr(settings, "PUBLIC_ORGANIZATION_ID", "")
    if not org or not is_auto():
        return False
    return send_weekly_summary(UUID(str(org)))
