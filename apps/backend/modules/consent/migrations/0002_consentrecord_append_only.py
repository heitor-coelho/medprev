"""Bloqueia UPDATE, DELETE e TRUNCATE em consent_consentrecord no PostgreSQL."""

from django.db import migrations

from shared.infrastructure.append_only import append_only_trigger


class Migration(migrations.Migration):
    dependencies = [("consent", "0001_initial")]
    operations = [append_only_trigger("consent_consentrecord")]
