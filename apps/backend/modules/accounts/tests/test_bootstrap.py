import pytest
from django.core import mail
from django.core.management import call_command

from modules.accounts.models import Membership

pytestmark = pytest.mark.django_db


def test_bootstrap_admin_creates_org_admin_and_sends_link(django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        call_command(
            "bootstrap_admin", org_name="Operação", email="admin@example.com", name="Admin"
        )
    m = Membership.objects.get(user__email="admin@example.com")
    assert m.role == Membership.Role.ADMIN
    assert not m.user.has_usable_password()
    assert len(mail.outbox) == 1
