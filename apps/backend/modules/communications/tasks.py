from uuid import UUID

from celery import shared_task

from .services import DELIVER_TASK, deliver, due_retries


@shared_task(name=DELIVER_TASK, ignore_result=True)
def deliver_communication(communication_id: str) -> None:
    deliver(UUID(communication_id))


@shared_task(name="communications.retry_due", ignore_result=True)
def retry_due() -> int:
    ids = due_retries()
    for comm_id in ids:
        deliver(comm_id)
    return len(ids)
