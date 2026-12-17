from http import HTTPStatus

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.urls import reverse

from internship_management.organization.models import Department
from internship_management.organization.models import Membership
from internship_management.users.models import Delegation
from internship_management.users.models import Permission
from internship_management.users.models import Role
from internship_management.users.tests.factories import UserFactory
from utils.enum import MembershipStatus
from utils.enum import RoleCode

pytestmark = pytest.mark.django_db


def make_user(role):
    return UserFactory.create(role=Role.get(role))


@pytest.fixture
def company_manager():
    return make_user(RoleCode.COMPANY_MANAGER)


@pytest.fixture
def department():
    return Department.objects.create(name="Engineering", code="ENG")


# Models -------------------------------------------------------------------


def test_appoint_manager_sets_and_clears_the_date(department, company_manager):
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    department.appoint_manager(manager, by=company_manager)
    assert department.manager == manager
    assert department.manager_since is not None
    department.appoint_manager(None, by=company_manager)
    assert department.manager_since is None


def test_only_a_manager_role_can_manage_a_department(department):
    with pytest.raises(ValidationError):
        department.appoint_manager(make_user(RoleCode.EMPLOYEE))


def test_department_names_and_codes_are_unique_among_live_rows(department):
    with pytest.raises(IntegrityError):
        Department.objects.create(name="Other", code="ENG")


def test_first_approved_membership_is_primary_and_one_primary_only(
    department, company_manager
):
    sales = Department.objects.create(name="Sales", code="SAL")
    user = make_user(RoleCode.EMPLOYEE)
    first = Membership.objects.create(user=user, department=department)
    second = Membership.objects.create(user=user, department=sales)
    first.approve(by=company_manager)
    second.approve(by=company_manager)
    first.refresh_from_db()
    assert first.is_primary
    assert not second.is_primary
    assert second.approved_by == company_manager
    assert second.approved_at is not None

    second.make_primary(by=user)
    first.refresh_from_db()
    assert not first.is_primary
    assert Membership.primary_for(user) == second


def test_primary_membership_cannot_end_while_others_remain(department, company_manager):
    sales = Department.objects.create(name="Sales", code="SAL")
    user = make_user(RoleCode.EMPLOYEE)
    first = Membership.objects.create(user=user, department=department)
    second = Membership.objects.create(user=user, department=sales)
    first.approve(by=company_manager)
    second.approve(by=company_manager)
    with pytest.raises(ValidationError):
        first.end(by=user)
    second.end(by=user)
    assert second.status == MembershipStatus.ENDED
    assert second.left_on is not None


def test_one_open_membership_per_department(department):
    user = make_user(RoleCode.EMPLOYEE)
    Membership.objects.create(user=user, department=department)
    with pytest.raises(IntegrityError):
        Membership.objects.create(user=user, department=department)


# Scoped access (FR-006) ------------------------------------------------------


def test_department_manager_rights_only_in_their_departments(department):
    other = Department.objects.create(name="Sales", code="SAL")
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    department.appoint_manager(manager)
    assert manager.has_access("membership.approve", department=department)
    assert not manager.has_access("membership.approve", department=other)


def test_delegation_scoped_to_one_department(department):
    other = Department.objects.create(name="Sales", code="SAL")
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    department.appoint_manager(manager)
    assistant = make_user(RoleCode.EMPLOYEE)
    delegation = Delegation.objects.create(
        granted_by=manager,
        granted_to=assistant,
        department=department,
    )
    delegation.grant(Permission.objects.filter(code="membership.approve"))
    assert assistant.has_access("membership.approve", department=department)
    assert not assistant.has_access("membership.approve", department=other)


def test_manager_cannot_delegate_for_a_department_they_do_not_manage(department):
    other = Department.objects.create(name="Sales", code="SAL")
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    department.appoint_manager(manager)
    delegation = Delegation.objects.create(
        granted_by=manager,
        granted_to=make_user(RoleCode.EMPLOYEE),
        department=other,
    )
    with pytest.raises(ValidationError):
        delegation.grant(Permission.objects.filter(code="membership.approve"))


# Views -------------------------------------------------------------------------


def test_company_manager_creates_a_department(client, company_manager):
    client.force_login(company_manager)
    response = client.post(
        reverse("departments:create"),
        {"name": "Finance", "code": "fin", "description": ""},
    )
    department = Department.objects.get(name="Finance")
    assert response.status_code == HTTPStatus.FOUND
    assert department.code == "FIN"
    assert department.created_by == company_manager


def test_employee_cannot_create_or_deactivate(client, department):
    client.force_login(make_user(RoleCode.EMPLOYEE))
    assert client.get(reverse("departments:create")).status_code == HTTPStatus.FORBIDDEN
    response = client.post(reverse("departments:toggle", args=[department.pk]))
    assert response.status_code == HTTPStatus.FORBIDDEN
    department.refresh_from_db()
    assert department.is_active


def test_join_request_then_manager_approves(client, department):
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    department.appoint_manager(manager)
    employee = make_user(RoleCode.EMPLOYEE)

    client.force_login(employee)
    client.post(reverse("departments:join", args=[department.pk]))
    membership = Membership.objects.get(user=employee, department=department)
    assert membership.status == MembershipStatus.PENDING

    response = client.post(reverse("departments:approve", args=[membership.pk]))
    assert response.status_code == HTTPStatus.FORBIDDEN

    client.force_login(manager)
    client.post(reverse("departments:approve", args=[membership.pk]))
    membership.refresh_from_db()
    assert membership.status == MembershipStatus.APPROVED
    assert membership.approved_by == manager
    assert membership.is_primary


def test_manager_of_another_department_cannot_approve(client, department):
    other = Department.objects.create(name="Sales", code="SAL")
    other_manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    other.appoint_manager(other_manager)
    membership = Membership.objects.create(
        user=make_user(RoleCode.EMPLOYEE),
        department=department,
    )
    client.force_login(other_manager)
    response = client.post(reverse("departments:approve", args=[membership.pk]))
    assert response.status_code == HTTPStatus.FORBIDDEN


def test_pages_render_for_each_role(client, department):
    for role in RoleCode.values:
        client.force_login(make_user(role))
        assert client.get(reverse("departments:list")).status_code == HTTPStatus.OK
        detail = client.get(reverse("departments:detail", args=[department.pk]))
        assert detail.status_code == HTTPStatus.OK


def test_external_next_url_is_ignored(client, department, company_manager):
    membership = Membership.objects.create(
        user=make_user(RoleCode.EMPLOYEE),
        department=department,
    )
    client.force_login(company_manager)
    response = client.post(
        reverse("departments:approve", args=[membership.pk]),
        {"next": "https://evil.example.com/"},
    )
    assert response.url == reverse("departments:list")
