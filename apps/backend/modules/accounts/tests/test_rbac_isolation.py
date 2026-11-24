import pytest
from django.test import Client

from modules.accounts.models import Membership
from modules.audit.models import AuditLog

pytestmark = pytest.mark.django_db
Role = Membership.Role
USERS = "/api/v1/users/"


@pytest.fixture
def two_orgs(make_org, make_member):
    a, b = make_org("Operação A"), make_org("Escritório B", "LAW_FIRM")
    return {
        "a_admin": make_member(a, Role.ADMIN),
        "a_operator": make_member(a, Role.OPERATOR),
        "b_admin": make_member(b, Role.ADMIN),
        "b_lawyer": make_member(b, Role.LAWYER),
    }


@pytest.mark.parametrize("role", [Role.OPERATOR, Role.LAWYER, Role.ANALYST])
def test_only_admin_manages_users(make_org, make_member, client_for, role):
    m = make_member(make_org(), role)
    c = client_for(m)
    assert c.get(USERS).status_code == 403
    r = c.post(
        USERS,
        {"email": "x@example.com", "name": "X", "role": "ADMIN"},
        content_type="application/json",
    )
    assert r.status_code == 403


def test_anonymous_gets_403():
    assert Client().get(USERS).status_code == 403


def test_admin_lists_only_own_organization(two_orgs, client_for):
    data = client_for(two_orgs["a_admin"]).get(USERS).json()
    ids = {row["id"] for row in data}
    assert ids == {str(two_orgs["a_admin"].id), str(two_orgs["a_operator"].id)}


def test_admin_cannot_change_member_of_other_organization(two_orgs, client_for):
    c = client_for(two_orgs["a_admin"])
    target = two_orgs["b_lawyer"]
    r = c.patch(f"{USERS}{target.id}/", {"role": "ADMIN"}, content_type="application/json")
    assert r.status_code == 404
    target.refresh_from_db()
    assert target.role == Role.LAWYER


def test_cannot_switch_to_organization_without_membership(two_orgs, client_for):
    c = client_for(two_orgs["a_admin"])
    r = c.post(
        "/api/v1/auth/organization/",
        {"organization_id": str(two_orgs["b_admin"].organization_id)},
        content_type="application/json",
    )
    assert r.status_code == 403


def test_session_with_foreign_org_id_gets_no_access(two_orgs, client_for):
    c = client_for(two_orgs["a_admin"])
    session = c.session
    session["auth:active_org"] = str(two_orgs["b_admin"].organization_id)
    session.save()
    assert c.get(USERS).status_code == 403
    assert c.get("/api/v1/organizations/current/").status_code == 403


def test_deactivated_membership_loses_access_immediately(two_orgs, client_for):
    c = client_for(two_orgs["a_operator"])
    assert c.get("/api/v1/organizations/current/").status_code == 200
    Membership.objects.filter(pk=two_orgs["a_operator"].pk).update(is_active=False)
    assert c.get("/api/v1/organizations/current/").status_code == 403


def test_invite_creates_user_and_sends_email(
    make_org, make_member, client_for, django_capture_on_commit_callbacks
):
    from django.core import mail

    admin = make_member(make_org(), Role.ADMIN)
    with django_capture_on_commit_callbacks(execute=True):
        r = client_for(admin).post(
            USERS,
            {"email": "nova@example.com", "name": "Nova Pessoa", "role": "LAWYER"},
            content_type="application/json",
        )
    assert r.status_code == 201
    assert r.json()["role"] == "LAWYER"
    assert len(mail.outbox) == 1
    assert "nova@example.com" in mail.outbox[0].to
    assert AuditLog.objects.filter(
        action="membership.created", organization_id=admin.organization_id
    ).exists()


def test_invite_duplicate_is_conflict(make_org, make_member, client_for):
    admin = make_member(make_org(), Role.ADMIN)
    other = make_member(admin.organization)
    r = client_for(admin).post(
        USERS,
        {"email": other.user.email, "name": "X", "role": "OPERATOR"},
        content_type="application/json",
    )
    assert r.status_code == 409


def test_last_admin_cannot_be_demoted(make_org, make_member, client_for):
    admin = make_member(make_org(), Role.ADMIN)
    r = client_for(admin).patch(
        f"{USERS}{admin.id}/", {"role": "OPERATOR"}, content_type="application/json"
    )
    assert r.status_code == 409


def test_role_change_is_audited(two_orgs, client_for):
    target = two_orgs["a_operator"]
    r = client_for(two_orgs["a_admin"]).patch(
        f"{USERS}{target.id}/", {"role": "ANALYST"}, content_type="application/json"
    )
    assert r.status_code == 200
    log = AuditLog.objects.get(action="membership.updated")
    assert log.metadata["role"] == {"from": "OPERATOR", "to": "ANALYST"}
    assert log.actor_id == two_orgs["a_admin"].user_id
