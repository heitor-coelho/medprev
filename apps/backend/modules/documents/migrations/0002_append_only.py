"""Bloqueia UPDATE, DELETE e TRUNCATE no registro de acessos a documentos (PostgreSQL)."""

from django.db import migrations

from shared.infrastructure.append_only import append_only_trigger


class Migration(migrations.Migration):
    dependencies = [("documents", "0001_initial")]
    operations = [append_only_trigger("documents_documentaccess")]
