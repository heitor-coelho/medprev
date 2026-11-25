from celery import shared_task
from django.utils import timezone

from .models import IdempotencyRecord

PURGE_TASK = "idempotency.purge_expired"


@shared_task(name=PURGE_TASK, ignore_result=True)
def purge_expired() -> int:
    deleted, _ = IdempotencyRecord.objects.filter(expires_at__lte=timezone.now()).delete()
    return deleted
