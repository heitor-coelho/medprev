import pytest

from modules.accounts.models import Membership
from modules.audit.models import AppendOnlyError, AuditLog
from modules.audit.public import record

pytestmark = pytest.mark.django_db


def test_record_redacts_personal_data():
    record("teste", metadata={"email": "a@b.com", "obs": "cpf 123.456.789-09", "stage": "x"})
    log = AuditLog.objects.get(action="teste")
    assert log.metadata["email"] == "[REDACTED]"
    assert "123.456.789-09" not in log.metadata["obs"]
    assert log.metadata["stage"] == "x"


def test_audit_log_cannot_be_updated_or_deleted():
    record("teste")
    log = AuditLog.objects.get(action="teste")
    log.action = "outra"
    with pytest.raises(AppendOnlyError):
        log.save()
    with pytest.raises(AppendOnlyError):
        log.delete()
    with pytest.raises(AppendOnlyError):
        AuditLog.objects.all().update(action="x")
    with pytest.raises(AppendOnlyError):
        AuditLog.objects.all().delete()


def test_database_blocks_raw_update_on_postgresql():
    from django.db import DatabaseError, connection, transaction

    if connection.vendor != "postgresql":
        pytest.skip("trigger só existe em PostgreSQL")
    record("teste")
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cur:
        cur.execute("UPDATE audit_auditlog SET action = 'alterado'")


def test_audit_endpoint_is_admin_only_and_scoped(make_org, make_member, client_for):
    a, b = make_org("A"), make_org("B")
    admin_a = make_member(a, Membership.Role.ADMIN)
    operator_a = make_member(a)
    record("evento.a", organization_id=a.id)
    record("evento.b", organization_id=b.id)
    assert client_for(operator_a).get("/api/v1/audit/").status_code == 403
    actions = [row["action"] for row in client_for(admin_a).get("/api/v1/audit/").json()["results"]]
    assert "evento.a" in actions
    assert "evento.b" not in actions


def test_dead_outbox_event_is_audited():
    from shared.infrastructure.outbox.models import OutboxEvent
    from shared.infrastructure.outbox.signals import event_dead

    event_dead.send(sender=OutboxEvent, event_id="ev-1", event_type="crm.lead_created", attempts=10)
    log = AuditLog.objects.get(action="outbox.event_dead")
    assert log.entity_type == "outbox_event"
    assert log.entity_id == "ev-1"
    assert log.metadata == {"event_type": "crm.lead_created", "attempts": 10}
