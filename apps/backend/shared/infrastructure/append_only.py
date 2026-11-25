"""Tabelas append-only: só INSERT. Bloqueio no ORM e, em PostgreSQL, por trigger.

Uso:
    class MeuRegistro(AppendOnlyModel): ...

    # na migration
    operations = [append_only_trigger("app_tabela")]
"""

from typing import Any, NoReturn

from django.db import migrations, models


class AppendOnlyError(Exception):
    pass


class AppendOnlyQuerySet[M: models.Model](models.QuerySet[M]):
    def update(self, **kwargs: Any) -> NoReturn:
        raise AppendOnlyError(f"{self.model._meta.db_table} é append-only")

    def delete(self) -> NoReturn:
        raise AppendOnlyError(f"{self.model._meta.db_table} é append-only")


class AppendOnlyModel(models.Model):
    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise AppendOnlyError(f"{self._meta.db_table} é append-only")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> NoReturn:
        raise AppendOnlyError(f"{self._meta.db_table} é append-only")


def append_only_trigger(table: str) -> migrations.RunPython:
    """Operação de migration que cria (ou remove) os triggers no PostgreSQL."""
    fn = f"{table}_append_only"
    create = f"""
CREATE OR REPLACE FUNCTION {fn}() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION '{table} é append-only (% bloqueado)', TG_OP;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER {table}_no_update_delete BEFORE UPDATE OR DELETE ON {table}
    FOR EACH ROW EXECUTE FUNCTION {fn}();
CREATE TRIGGER {table}_no_truncate BEFORE TRUNCATE ON {table}
    FOR EACH STATEMENT EXECUTE FUNCTION {fn}();
"""
    drop = f"""
DROP TRIGGER IF EXISTS {table}_no_truncate ON {table};
DROP TRIGGER IF EXISTS {table}_no_update_delete ON {table};
DROP FUNCTION IF EXISTS {fn}();
"""

    def forwards(apps: Any, schema_editor: Any) -> None:
        if schema_editor.connection.vendor == "postgresql":
            schema_editor.execute(create, params=None)

    def backwards(apps: Any, schema_editor: Any) -> None:
        if schema_editor.connection.vendor == "postgresql":
            schema_editor.execute(drop, params=None)

    return migrations.RunPython(forwards, backwards)
