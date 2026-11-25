import uuid
from typing import Any

import pytest
from django.db import connection

from modules.accounts.models import Membership
from modules.audit.models import AuditLog
from modules.consent import services as consent
from modules.consent.models import Channel, Purpose, Source
from modules.crm.models import Lead, LeadActivity
from modules.documents import services
from modules.documents.models import Document, DocumentAccess
from shared.infrastructure.antivirus import EICAR, FakeScanner
from shared.infrastructure.append_only import AppendOnlyError
from shared.infrastructure.outbox.service import relay_pending
from shared.infrastructure.storage import MemoryStorage
from shared.utilities.fingerprint import fingerprint

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.7\n" + b"0" * 2000


@pytest.fixture(autouse=True)
def _clean_storage():
    MemoryStorage.objects.clear()
    FakeScanner.available = True


@pytest.fixture
def scenario(make_org, make_member, client_for):
    org = make_org("Operação")
    text = consent.create_text(
        org.id,
        Purpose.LAW_FIRM_SHARING,
        Channel.NONE,
        "Autorizo o encaminhamento ao escritório.",
        uuid.uuid4(),
    )
    consent.approve_text(text.id, org.id, uuid.uuid4())
    email = "medica@example.com"
    lead = Lead.objects.create(
        organization_id=org.id,
        full_name="Helena Martins",
        email=email,
        email_fingerprint=fingerprint("email", email),
        uf="RN",
        stage="AWAITING_DOCUMENTS",
    )
    consent.grant(
        organization_id=org.id,
        subject_id=lead.id,
        purpose=Purpose.LAW_FIRM_SHARING,
        channel=Channel.NONE,
        source=Source.WEB_FORM,
    )
    operator = make_member(org)
    return {
        "org": org,
        "lead": lead,
        "operator": client_for(operator),
        "lawyer": client_for(make_member(org, Membership.Role.LAWYER)),
    }


def link_token(s: dict[str, Any]) -> str:
    res = s["operator"].post("/api/v1/documents/upload-links/", {"lead_id": str(s["lead"].id)})
    assert res.status_code == 201
    assert res.json()["path"].startswith("/enviar#")
    return str(res.json()["token"])


def doctor_upload(
    client: Any, token: str, data: bytes, content_type: str = "application/pdf", capture: Any = None
) -> Any:
    """Simula o médico: pede o endereço, "envia" ao armazenamento e confirma."""
    start = client.post(
        f"/api/v1/documents/link/{token}/upload/",
        {
            "kind": "CNIS",
            "file_name": "CNIS Helena.pdf",
            "content_type": content_type,
            "size": len(data),
        },
        content_type="application/json",
    )
    assert start.status_code == 201, start.json()
    ticket = start.json()
    MemoryStorage.put(
        f"leads/{Document.objects.get(pk=ticket['document_id']).lead_id}/{ticket['document_id']}",
        data,
        content_type,
    )
    url = f"/api/v1/documents/link/{token}/{ticket['document_id']}/complete/"
    if capture is None:
        return client.post(url)
    with capture(execute=True) as callbacks:
        res = client.post(url)
    assert len(callbacks) == 1  # verificação agendada ao confirmar
    return res


def test_doctor_sends_cnis_and_lead_moves_to_documents_received(
    scenario, client, django_capture_on_commit_callbacks
):
    token = link_token(scenario)
    page = client.get(f"/api/v1/documents/link/{token}/").json()
    assert page["greeting_name"] == "Helena"

    done = doctor_upload(client, token, PDF, capture=django_capture_on_commit_callbacks)
    assert done.status_code == 200
    doc = Document.objects.get()
    assert doc.status == Document.Status.CLEAN  # tarefa síncrona nos testes
    assert len(doc.sha256) == 64
    assert "Helena" not in doc.storage_key
    assert doc.download_name.startswith("cnis-")

    relay_pending()  # evento -> CRM
    lead = scenario["lead"]
    lead.refresh_from_db()
    assert lead.stage == "DOCUMENTS_RECEIVED"
    assert LeadActivity.objects.filter(lead=lead, kind="DOCUMENT_RECEIVED").exists()


def test_infected_file_is_blocked_and_deleted(scenario, client, django_capture_on_commit_callbacks):
    token = link_token(scenario)
    doctor_upload(client, token, b"%PDF-1.4\n" + EICAR, capture=django_capture_on_commit_callbacks)
    doc = Document.objects.get()
    assert doc.status == Document.Status.INFECTED
    assert doc.storage_key not in MemoryStorage.objects  # quarentena: apagado
    res = scenario["operator"].post(f"/api/v1/documents/{doc.id}/download/")
    assert res.status_code == 400


def test_file_content_must_match_declared_type(
    scenario, client, django_capture_on_commit_callbacks
):
    token = link_token(scenario)
    doctor_upload(
        client,
        token,
        b"MZ\x90\x00 executavel disfarcado de pdf" + b"0" * 100,
        capture=django_capture_on_commit_callbacks,
    )
    doc = Document.objects.get()
    assert doc.status == Document.Status.REJECTED
    assert "tipo" in doc.rejection_reason


def test_only_pdf_jpg_png_and_size_limit(scenario, client, django_capture_on_commit_callbacks):
    token = link_token(scenario)
    bad_type = client.post(
        f"/api/v1/documents/link/{token}/upload/",
        {
            "kind": "CNIS",
            "file_name": "x.exe",
            "content_type": "application/x-msdownload",
            "size": 10,
        },
        content_type="application/json",
    )
    assert bad_type.status_code == 400
    too_big = client.post(
        f"/api/v1/documents/link/{token}/upload/",
        {
            "kind": "CNIS",
            "file_name": "x.pdf",
            "content_type": "application/pdf",
            "size": 50 * 1024 * 1024,
        },
        content_type="application/json",
    )
    assert too_big.status_code == 400


def test_completing_before_the_file_arrives_fails(
    scenario, client, django_capture_on_commit_callbacks
):
    token = link_token(scenario)
    start = client.post(
        f"/api/v1/documents/link/{token}/upload/",
        {"kind": "CNIS", "file_name": "x.pdf", "content_type": "application/pdf", "size": len(PDF)},
        content_type="application/json",
    ).json()
    res = client.post(f"/api/v1/documents/link/{token}/{start['document_id']}/complete/")
    assert res.status_code == 400
    assert Document.objects.get().status == Document.Status.PENDING_UPLOAD


def test_scanner_down_keeps_document_waiting_and_retries(
    scenario, client, django_capture_on_commit_callbacks
):
    FakeScanner.available = False
    token = link_token(scenario)
    doctor_upload(client, token, PDF, capture=django_capture_on_commit_callbacks)
    doc = Document.objects.get()
    assert doc.status == Document.Status.UPLOADED  # não libera sem antivírus
    FakeScanner.available = True
    services.scan(doc.id)
    doc.refresh_from_db()
    assert doc.status == Document.Status.CLEAN


def test_download_link_is_short_lived_and_logged(
    scenario, client, django_capture_on_commit_callbacks
):
    token = link_token(scenario)
    doctor_upload(client, token, PDF, capture=django_capture_on_commit_callbacks)
    doc = Document.objects.get()
    res = scenario["operator"].post(f"/api/v1/documents/{doc.id}/download/")
    assert res.status_code == 200
    assert res.json()["expires_in"] == 60
    assert "expires=60" in res.json()["url"]
    assert DocumentAccess.objects.filter(document=doc, action="DOWNLOAD_URL_ISSUED").exists()
    assert AuditLog.objects.filter(action="document.downloaded", entity_id=str(doc.id)).exists()
    with pytest.raises(AppendOnlyError):
        DocumentAccess.objects.first().delete()  # type: ignore[union-attr]


def test_lawyer_downloads_only_forwarded_leads(
    scenario, client, django_capture_on_commit_callbacks
):
    token = link_token(scenario)
    doctor_upload(client, token, PDF, capture=django_capture_on_commit_callbacks)
    doc = Document.objects.get()
    assert scenario["lawyer"].post(f"/api/v1/documents/{doc.id}/download/").status_code == 404
    Lead.objects.filter(pk=scenario["lead"].pk).update(stage="FORWARDED")
    assert scenario["lawyer"].post(f"/api/v1/documents/{doc.id}/download/").status_code == 200


def test_no_link_without_sharing_authorization(
    scenario, client, django_capture_on_commit_callbacks
):
    token = link_token(scenario)
    consent.revoke(
        organization_id=scenario["org"].id,
        subject_id=scenario["lead"].id,
        purpose=Purpose.LAW_FIRM_SHARING,
        channel=Channel.NONE,
        source=Source.SELF_SERVICE,
    )
    assert (
        scenario["operator"]
        .post("/api/v1/documents/upload-links/", {"lead_id": str(scenario["lead"].id)})
        .status_code
        == 400
    )
    assert (
        client.get(f"/api/v1/documents/link/{token}/").status_code == 400
    )  # link antigo para de valer
    assert client.get("/api/v1/documents/link/token-falso/").status_code == 404


def test_original_file_name_is_encrypted(scenario, client, django_capture_on_commit_callbacks):
    token = link_token(scenario)
    doctor_upload(client, token, PDF, capture=django_capture_on_commit_callbacks)
    with connection.cursor() as cur:
        cur.execute("SELECT original_name FROM documents_document")
        (raw,) = cur.fetchone()
    assert "Helena" not in raw
