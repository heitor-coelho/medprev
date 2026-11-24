import pytest

from shared.utilities.mail import mailer_from_url


def test_submission_url_with_credentials():
    m = mailer_from_url("submission://user%40x.com:p%40ss@smtp-relay.brevo.com:587")
    assert m["OPTIONS"]["host"] == "smtp-relay.brevo.com"
    assert m["OPTIONS"]["use_tls"] is True
    assert m["OPTIONS"]["username"] == "user@x.com"
    assert m["OPTIONS"]["password"] == "p@ss"


def test_console_and_invalid():
    assert mailer_from_url("console://")["BACKEND"].endswith("console.EmailBackend")
    with pytest.raises(ValueError, match="esquema"):
        mailer_from_url("ftp://x")
