"""Gera protocolo para leads criados antes do modo automático."""

import secrets

from django.conf import settings
from django.db import migrations

ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def forwards(apps, schema_editor):  # type: ignore[no-untyped-def]
    Lead = apps.get_model("crm", "Lead")
    used = set(Lead.objects.exclude(protocol=None).values_list("protocol", flat=True))
    prefix = getattr(settings, "PROTOCOL_PREFIX", "TM")
    for lead in Lead.objects.filter(protocol=None).only("id"):
        code = ""
        while not code or code in used:
            code = f"{prefix}-" + "".join(secrets.choice(ALPHABET) for _ in range(5))
        used.add(code)
        Lead.objects.filter(pk=lead.pk).update(protocol=code)


class Migration(migrations.Migration):
    dependencies = [("crm", "0005_remove_lead_lead_email_unique_lead_protocol_and_more")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
