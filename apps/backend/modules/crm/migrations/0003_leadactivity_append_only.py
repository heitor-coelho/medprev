"""Bloqueia UPDATE, DELETE e TRUNCATE no histórico de atendimento (PostgreSQL)."""

from django.db import migrations

from shared.infrastructure.append_only import append_only_trigger


class Migration(migrations.Migration):
    dependencies = [("crm", "0002_leadactivity")]
    operations = [append_only_trigger("crm_leadactivity")]
