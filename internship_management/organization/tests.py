from http import HTTPStatus

import pytest
from django.urls import reverse

from internship_management.organization.models import Invitation
from internship_management.users.models import Role
from internship_management.users.models import User
from internship_management.users.tests.factories import UserFactory
from utils.enum import RoleCode

pytestmark = pytest.mark.django_db


def test_only_users_with_invite_permission_can_invite(client):
    intern = UserFactory.create(role=Role.get(RoleCode.INTERN))
    client.force_login(intern)
    assert (
        client.get(reverse("organization:invitation_create")).status_code
        == HTTPStatus.FORBIDDEN
    )

    manager = UserFactory.create(role=Role.get(RoleCode.DEPARTMENT_MANAGER))
    client.force_login(manager)
    assert (
        client.get(reverse("organization:invitation_create")).status_code
        == HTTPStatus.OK
    )


def test_invitation_offers_every_role_but_company_manager(client):
    manager = UserFactory.create(role=Role.get(RoleCode.COMPANY_MANAGER))
    client.force_login(manager)
    form = client.get(reverse("organization:invitation_create")).context["form"]
    codes = set(form.fields["role"].queryset.values_list("code", flat=True))
    assert codes == {RoleCode.DEPARTMENT_MANAGER, RoleCode.EMPLOYEE, RoleCode.INTERN}


def test_accepting_an_invitation_creates_the_user_with_its_role(client):
    manager = UserFactory.create(role=Role.get(RoleCode.COMPANY_MANAGER))
    invitation = Invitation.objects.create(
        email="new.employee@example.com",
        role=Role.get(RoleCode.EMPLOYEE),
        invited_by=manager,
        token="tok-123",
    )
    response = client.post(
        reverse("organization:invitation_setup", kwargs={"token": invitation.token}),
        {
            "first_name": "Grace",
            "last_name": "Hopper",
            "password1": "Str0ng-Passw0rd!",
            "password2": "Str0ng-Passw0rd!",
        },
    )
    assert response.status_code == HTTPStatus.OK
    user = User.objects.get(email="new.employee@example.com")
    assert user.role.code == RoleCode.EMPLOYEE
    assert user.get_full_name() == "Grace Hopper"
    invitation.refresh_from_db()
    assert invitation.status == "ACCEPTED"


def test_self_signup_creates_an_inactive_intern(client):
    client.post(
        reverse("users:signup"),
        {
            "first_name": "Alan",
            "last_name": "Turing",
            "email": "alan@example.com",
            "password1": "Str0ng-Passw0rd!",
            "password2": "Str0ng-Passw0rd!",
        },
    )
    user = User.objects.get(email="alan@example.com")
    assert user.role.code == RoleCode.INTERN
    assert not user.is_active
