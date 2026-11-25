"""Envio, verificação e download de documentos."""

import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.utils import timezone

from modules.audit.public import record as audit
from modules.consent.public import Channel, Purpose, active_grant
from modules.crm.public import lead_exists
from shared.domain.events import DomainEvent
from shared.exceptions import DomainError
from shared.infrastructure.antivirus import ScannerUnavailableError, get_scanner
from shared.infrastructure.celery_adapters import enqueue_on_commit
from shared.infrastructure.outbox.service import publish_event
from shared.infrastructure.storage import get_storage

from . import events
from .models import ALLOWED_TYPES, Document, DocumentAccess

logger = logging.getLogger(__name__)

LINK_SALT = "documents.upload_link"
SCAN_TASK = "documents.scan"
MAGIC = {
    "application/pdf": [b"%PDF-"],
    "image/jpeg": [b"\xff\xd8\xff"],
    "image/png": [b"\x89PNG\r\n\x1a\n"],
}


class DocumentError(DomainError):
    pass


class DocumentNotFoundError(DocumentError):
    pass


# --- link de envio do médico -----------------------------------------------------


def _require_sharing(organization_id: UUID, lead_id: UUID) -> None:
    if not lead_exists(organization_id, lead_id):
        raise DocumentNotFoundError("Lead não encontrado.")
    if active_grant(lead_id, Purpose.LAW_FIRM_SHARING, Channel.NONE) is None:
        raise DocumentError(
            "O médico não autorizou o encaminhamento ao escritório; não peça documentos."
        )


def make_upload_link(organization_id: UUID, lead_id: UUID, actor_id: UUID) -> tuple[str, str]:
    """Token do link de envio (vai depois do # na URL) e a data de expiração."""
    _require_sharing(organization_id, lead_id)
    token = signing.dumps(
        {"o": str(organization_id), "l": str(lead_id)}, salt=LINK_SALT, compress=True
    )
    expires = timezone.now() + timedelta(days=settings.DOCUMENT_UPLOAD_LINK_DAYS)
    audit(
        "document.upload_link_created",
        actor_id=actor_id,
        organization_id=organization_id,
        entity_type="lead",
        entity_id=lead_id,
    )
    return token, expires.isoformat()


def read_upload_link(token: str) -> tuple[UUID, UUID]:
    try:
        data = signing.loads(
            token, salt=LINK_SALT, max_age=settings.DOCUMENT_UPLOAD_LINK_DAYS * 86400
        )
        org, lead = UUID(data["o"]), UUID(data["l"])
    except (signing.BadSignature, KeyError, ValueError, TypeError) as exc:
        raise DocumentNotFoundError("Link inválido ou expirado.") from exc
    _require_sharing(org, lead)
    return org, lead


# --- envio --------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class UploadTicket:
    document: Document
    upload_url: str
    expires_in: int


def _log(
    doc: Document, action: str, via: str, actor_id: UUID | None, ip: str | None, detail: str = ""
) -> None:
    DocumentAccess.objects.create(
        document=doc, action=action, via=via, actor_id=actor_id, ip=ip, detail=detail
    )


@transaction.atomic
def start_upload(
    *,
    organization_id: UUID,
    lead_id: UUID,
    kind: str,
    file_name: str,
    content_type: str,
    size: int,
    channel: str,
    actor_id: UUID | None,
    ip: str | None,
) -> UploadTicket:
    _require_sharing(organization_id, lead_id)
    if kind not in Document.Kind.values:
        raise DocumentError("Tipo de documento inválido.")
    if content_type not in ALLOWED_TYPES:
        raise DocumentError("Envie o arquivo em PDF, JPG ou PNG.")
    if not 0 < size <= settings.DOCUMENT_MAX_BYTES:
        raise DocumentError(
            f"O arquivo deve ter até {settings.DOCUMENT_MAX_BYTES // (1024 * 1024)} MB."
        )
    doc_id = uuid.uuid7()
    doc = Document.objects.create(
        id=doc_id,
        organization_id=organization_id,
        lead_id=lead_id,
        kind=kind,
        channel=channel,
        original_name=file_name.strip()[:200] or "arquivo",
        content_type=content_type,
        size=size,
        storage_key=f"leads/{lead_id}/{doc_id}",
        uploaded_by=actor_id,
        retention_until=(timezone.now() + timedelta(days=settings.DOCUMENT_RETENTION_DAYS)).date(),
    )
    expires = settings.DOCUMENT_UPLOAD_URL_SECONDS
    url = get_storage().presign_put(doc.storage_key, content_type, size, expires)
    _log(doc, DocumentAccess.Action.UPLOAD_URL_ISSUED, channel, actor_id, ip)
    return UploadTicket(document=doc, upload_url=url, expires_in=expires)


@transaction.atomic
def complete_upload(
    organization_id: UUID, lead_id: UUID, document_id: UUID, actor_id: UUID | None, ip: str | None
) -> Document:
    doc = (
        Document.objects.select_for_update()
        .filter(pk=document_id, organization_id=organization_id, lead_id=lead_id)
        .first()
    )
    if doc is None:
        raise DocumentNotFoundError("Documento não encontrado.")
    if doc.status != Document.Status.PENDING_UPLOAD:
        return doc
    info = get_storage().head(doc.storage_key)
    if info is None:
        raise DocumentError("O arquivo ainda não chegou. Tente enviar de novo.")
    if info.size != doc.size:
        raise DocumentError("O arquivo recebido não confere com o informado. Envie de novo.")
    doc.status = Document.Status.UPLOADED
    doc.uploaded_at = timezone.now()
    doc.save(update_fields=["status", "uploaded_at", "updated_at"])
    _log(doc, DocumentAccess.Action.UPLOADED, doc.channel, actor_id, ip)
    audit(
        "document.uploaded",
        actor_id=actor_id,
        organization_id=organization_id,
        entity_type="document",
        entity_id=doc.id,
        metadata={"kind": doc.kind, "channel": doc.channel, "lead_id": str(lead_id)},
    )
    enqueue_on_commit(SCAN_TASK, str(doc.id))
    return doc


# --- verificação --------------------------------------------------------------------


def scan(document_id: UUID) -> Document | None:
    """Confere tipo real, tamanho e antivírus. Antivírus fora do ar: tenta depois."""
    with transaction.atomic():
        doc = (
            Document.objects.select_for_update(skip_locked=True)
            .filter(pk=document_id, status=Document.Status.UPLOADED)
            .first()
        )
        if doc is None:
            return None
        storage = get_storage()
        data = storage.read(doc.storage_key, settings.DOCUMENT_MAX_BYTES + 1)
        reason = ""
        if len(data) != doc.size:
            reason = "Tamanho do arquivo não confere."
        elif not any(data.startswith(m) for m in MAGIC[doc.content_type]):
            reason = "O conteúdo do arquivo não é do tipo informado."
        signature = ""
        if not reason:
            try:
                result = get_scanner().scan(data)
            except ScannerUnavailableError:
                logger.warning("documents.scanner_unavailable", extra={"document_id": str(doc.id)})
                return doc
            signature = result.signature
        doc.sha256 = hashlib.sha256(data).hexdigest()
        doc.scanned_at = timezone.now()
        if reason:
            doc.status = Document.Status.REJECTED
            doc.rejection_reason = reason
        elif signature:
            doc.status = Document.Status.INFECTED
            doc.rejection_reason = "Arquivo bloqueado pelo antivírus."
        else:
            doc.status = Document.Status.CLEAN
        doc.save(update_fields=["sha256", "scanned_at", "status", "rejection_reason", "updated_at"])
        _log(doc, DocumentAccess.Action.SCANNED, "SYSTEM", None, None, doc.status)
        if doc.status != Document.Status.CLEAN:
            storage.delete(doc.storage_key)  # quarentena: o arquivo não fica guardado
            logger.warning(
                "documents.blocked",
                extra={"document_id": str(doc.id), "status": doc.status, "signature": signature},
            )
        audit(
            "document.scanned",
            organization_id=doc.organization_id,
            entity_type="document",
            entity_id=doc.id,
            metadata={"status": doc.status, "kind": doc.kind},
        )
        publish_event(
            DomainEvent(
                event_type=events.SCANNED,
                aggregate_type="document",
                aggregate_id=str(doc.id),
                payload={
                    "organization_id": str(doc.organization_id),
                    "lead_id": str(doc.lead_id),
                    "kind": doc.kind,
                    "status": doc.status,
                },
            )
        )
        return doc


def pending_scans(limit: int = 20) -> list[UUID]:
    cutoff = timezone.now() - timedelta(seconds=30)
    return list(
        Document.objects.filter(status=Document.Status.UPLOADED, uploaded_at__lte=cutoff)
        .order_by("uploaded_at")
        .values_list("id", flat=True)[:limit]
    )


# --- download --------------------------------------------------------------------------


def download_url(doc: Document, actor_id: UUID, ip: str | None) -> str:
    if doc.status != Document.Status.CLEAN:
        raise DocumentError("Documento indisponível para download.")
    seconds = settings.DOCUMENT_DOWNLOAD_URL_SECONDS
    url = get_storage().presign_get(doc.storage_key, doc.download_name, seconds)
    _log(doc, DocumentAccess.Action.DOWNLOAD_URL_ISSUED, "PANEL", actor_id, ip)
    audit(
        "document.downloaded",
        actor_id=actor_id,
        organization_id=doc.organization_id,
        entity_type="document",
        entity_id=doc.id,
        metadata={"kind": doc.kind},
    )
    return url
