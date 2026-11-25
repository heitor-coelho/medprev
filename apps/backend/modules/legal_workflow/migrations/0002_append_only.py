"""Bloqueia UPDATE, DELETE e TRUNCATE em legal_workflow_legaldecision (PostgreSQL)."""

from django.db import migrations

from shared.infrastructure.append_only import append_only_trigger


class Migration(migrations.Migration):
    dependencies = [("legal_workflow", "0001_initial")]
    operations = [append_only_trigger("legal_workflow_legaldecision")]
