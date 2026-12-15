from datetime import timedelta
from http import HTTPStatus

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.urls import reverse
from django.utils import timezone

from internship_management.users.models import Delegation
from internship_management.users.models import Permission
from internship_management.users.models import Role
from internship_management.users.models import User
from internship_management.users.tests.factories import UserFactory
from utils.enum import RoleCode

pytestmark = pytest.mark.django_db


def make_user(role: str, **kwargs) -> User:
    return UserFactory.create(role=Role.get(role), **kwargs)


def test_the_four_standard_roles_are_seeded():
    assert set(Role.objects.values_list("code", flat=True)) == set(RoleCode.values)
    company = Role.get(RoleCode.COMPANY_MANAGER)
    assert company.permissions.count() == Permission.objects.count()


def test_role_permissions_decide_access():
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    intern = make_user(RoleCode.INTERN)
    assert manager.has_access("task.validate")
    assert not intern.has_access("task.validate")
    assert intern.has_access("report.submit")


def test_deactivated_user_loses_access_but_is_kept():
    manager = make_user(RoleCode.COMPANY_MANAGER)
    manager.deactivate()
    manager.refresh_from_db()
    assert not manager.is_active
    assert manager.deactivated_at is not None
    assert not manager.has_access("user.invite")
    manager.reactivate()
    assert manager.has_access("user.invite")


def test_deactivated_account_must_be_inactive():
    user = make_user(RoleCode.EMPLOYEE)
    user.deactivated_at = timezone.now()
    with pytest.raises(IntegrityError):
        user.save()


def test_delegation_adds_permissions_for_its_dates():
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    assistant = make_user(RoleCode.EMPLOYEE)
    assert not assistant.has_access("task.assign")

    delegation = Delegation.objects.create(granted_by=manager, granted_to=assistant)
    delegation.grant(Permission.objects.filter(code="task.assign"))
    assert assistant.has_access("task.assign")

    delegation.end_date = timezone.localdate() - timedelta(days=1)
    delegation.start_date = delegation.end_date
    delegation.save()
    assert not assistant.has_access("task.assign")


def test_revoked_delegation_gives_nothing():
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    assistant = make_user(RoleCode.EMPLOYEE)
    delegation = Delegation.objects.create(granted_by=manager, granted_to=assistant)
    delegation.grant(Permission.objects.filter(code="task.assign"))
    delegation.revoke(by=manager)
    assert not assistant.has_access("task.assign")


def test_cannot_delegate_a_permission_not_held():
    employee = make_user(RoleCode.EMPLOYEE)
    other = make_user(RoleCode.INTERN)
    delegation = Delegation.objects.create(granted_by=employee, granted_to=other)
    with pytest.raises(ValidationError):
        delegation.grant(Permission.objects.filter(code="user.deactivate"))
    assert not delegation.permissions.exists()


def test_cannot_delegate_to_oneself():
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    with pytest.raises(IntegrityError):
        Delegation.objects.create(granted_by=manager, granted_to=manager)


def test_new_users_default_to_intern_and_superusers_to_company_manager():
    user = User.objects.create_user(
        email="a@example.com", password="x", first_name="A", last_name="B",
    )
    admin = User.objects.create_superuser(
        email="b@example.com", password="x", first_name="C", last_name="D",
    )
    assert user.role.code == RoleCode.INTERN
    assert admin.role.code == RoleCode.COMPANY_MANAGER


@pytest.mark.parametrize(
    "role",
    [
        RoleCode.COMPANY_MANAGER,
        RoleCode.DEPARTMENT_MANAGER,
        RoleCode.EMPLOYEE,
        RoleCode.INTERN,
    ],
)
def test_every_role_gets_a_dashboard(client, role):
    user = make_user(role)
    client.force_login(user)
    response = client.get(reverse("users:dashboard"))
    assert response.status_code == HTTPStatus.OK
    assert Role.get(role).name.lower() in response.content.decode().lower()
