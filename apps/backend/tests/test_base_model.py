import uuid

from shared.infrastructure.models import BaseModel


def test_primary_key_defaults_to_uuid_v7():
    field = BaseModel._meta.get_field("id")
    value = field.get_default()
    assert isinstance(value, uuid.UUID)
    assert value.version == 7
