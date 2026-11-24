import pytest
from cryptography.fernet import Fernet, InvalidToken
from django.test import override_settings

from shared.infrastructure import crypto


def test_roundtrip_and_ciphertext_differs():
    token = crypto.encrypt("segredo")
    assert token != "segredo"
    assert crypto.decrypt(token) == "segredo"


def test_key_rotation_keeps_old_data_readable(settings):
    old = crypto.encrypt("dado antigo")
    new_key = Fernet.generate_key().decode()
    with override_settings(FIELD_ENCRYPTION_KEYS=[new_key, *settings.FIELD_ENCRYPTION_KEYS]):
        assert crypto.decrypt(old) == "dado antigo"
        fresh = crypto.encrypt("dado novo")
    with pytest.raises(InvalidToken):
        crypto.decrypt(fresh)  # sem a chave nova, não decifra
