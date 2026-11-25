from uuid import UUID

from celery import shared_task

from .services import SCAN_TASK, pending_scans, scan


@shared_task(name=SCAN_TASK, ignore_result=True)
def scan_document(document_id: str) -> None:
    scan(UUID(document_id))


@shared_task(name="documents.scan_pending", ignore_result=True)
def scan_pending() -> int:
    """Rede de segurança: verifica o que ficou para trás (antivírus fora do ar, falha)."""
    ids = pending_scans()
    for doc_id in ids:
        scan(doc_id)
    return len(ids)
