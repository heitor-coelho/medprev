"""Bloqueia UPDATE, DELETE e TRUNCATE em assessments_assessment (PostgreSQL)."""

from django.db import migrations

from shared.infrastructure.append_only import append_only_trigger


class Migration(migrations.Migration):
    dependencies = [("assessments", "0001_initial")]
    operations = [append_only_trigger("assessments_assessment")]
