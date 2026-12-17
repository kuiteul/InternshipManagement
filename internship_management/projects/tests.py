from datetime import date
from http import HTTPStatus

import pytest
from django.db import IntegrityError
from django.urls import reverse

from internship_management.organization.models import Department
from internship_management.projects.access import visible_projects
from internship_management.projects.models import Participation
from internship_management.projects.models import Project
from internship_management.users.models import Role
from internship_management.users.tests.factories import UserFactory
from utils.enum import ProjectStatus
from utils.enum import RoleCode

pytestmark = pytest.mark.django_db


def make_user(role):
    return UserFactory.create(role=Role.get(role))


@pytest.fixture
def eng():
    return Department.objects.create(name="Engineering", code="ENG")


@pytest.fixture
def sales():
    return Department.objects.create(name="Sales", code="SAL")


def make_project(creator, *departments, **kwargs):
    project = Project.objects.create(
        created_by=creator,
        title=kwargs.pop("title", "Website"),
        start_date=date(2026, 1, 5),
        target_end_date=date(2026, 3, 31),
        **kwargs,
    )
    project.departments.set(departments)
    return project


def form_data(department, **extra):
    data = {
        "title": "Mobile app",
        "objectives": "Ship v1",
        "description": "",
        "priority": "HIGH",
        "start_date": "2026-02-01",
        "target_end_date": "2026-06-30",
        "departments": [str(department.pk)],
        "coordinator": "",
    }
    data.update(extra)
    return data


def test_company_manager_creates_a_project(client, eng):
    manager = make_user(RoleCode.COMPANY_MANAGER)
    client.force_login(manager)
    response = client.post(reverse("projects:create"), form_data(eng))
    project = Project.objects.get(title="Mobile app")
    assert response.status_code == HTTPStatus.FOUND
    assert project.created_by == manager
    assert list(project.departments.all()) == [eng]


def test_department_manager_creates_only_in_their_departments(client, eng, sales):
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    eng.appoint_manager(manager)
    client.force_login(manager)
    response = client.post(reverse("projects:create"), form_data(sales))
    assert response.status_code == HTTPStatus.OK  # form error: department not allowed
    assert not Project.objects.exists()
    client.post(reverse("projects:create"), form_data(eng))
    assert Project.objects.filter(departments=eng).exists()


def test_employee_cannot_create(client, eng):
    client.force_login(make_user(RoleCode.EMPLOYEE))
    assert client.get(reverse("projects:create")).status_code == HTTPStatus.FORBIDDEN


def test_end_date_must_follow_start(client, eng):
    client.force_login(make_user(RoleCode.COMPANY_MANAGER))
    client.post(
        reverse("projects:create"), form_data(eng, target_end_date="2026-01-01")
    )
    assert not Project.objects.exists()


def test_employees_only_see_projects_they_take_part_in(client, eng):
    creator = make_user(RoleCode.COMPANY_MANAGER)
    mine = make_project(creator, eng, title="Mine")
    other = make_project(creator, eng, title="Other")
    employee = make_user(RoleCode.EMPLOYEE)
    Participation.objects.create(project=mine, user=employee)
    assert list(visible_projects(employee)) == [mine]
    client.force_login(employee)
    assert client.get(mine.get_absolute_url()).status_code == HTTPStatus.OK
    assert client.get(other.get_absolute_url()).status_code == HTTPStatus.FORBIDDEN


def test_department_manager_sees_projects_of_their_department(eng, sales):
    creator = make_user(RoleCode.COMPANY_MANAGER)
    in_eng = make_project(creator, eng, title="Eng")
    make_project(creator, sales, title="Sales")
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    eng.appoint_manager(manager)
    assert list(visible_projects(manager)) == [in_eng]


def test_add_and_remove_participant_keeps_history(client, eng):
    creator = make_user(RoleCode.COMPANY_MANAGER)
    project = make_project(creator, eng)
    intern = make_user(RoleCode.INTERN)
    client.force_login(creator)
    client.post(
        reverse("projects:participant_add", args=[project.pk]),
        {"user": str(intern.pk), "project_role": "MEMBER"},
    )
    participation = Participation.objects.get(project=project, user=intern)
    client.post(
        reverse("projects:participant_remove", args=[project.pk, participation.pk])
    )
    participation.refresh_from_db()
    assert participation.left_on is not None
    assert not project.is_participant(intern)


def test_one_open_participation_per_person(eng):
    creator = make_user(RoleCode.COMPANY_MANAGER)
    project = make_project(creator, eng)
    user = make_user(RoleCode.EMPLOYEE)
    Participation.objects.create(project=project, user=user)
    with pytest.raises(IntegrityError):
        Participation.objects.create(project=project, user=user)


def test_archiving_keeps_the_project(client, eng):
    creator = make_user(RoleCode.COMPANY_MANAGER)
    project = make_project(creator, eng)
    client.force_login(creator)
    client.post(reverse("projects:status", args=[project.pk]), {"status": "ARCHIVED"})
    project.refresh_from_db()
    assert project.status == ProjectStatus.ARCHIVED
    assert project.archived_at is not None
    listing = client.get(reverse("projects:list"))
    assert project not in listing.context["projects"]
    listing = client.get(reverse("projects:list") + "?archived=1")
    assert project in listing.context["projects"]


def test_participant_cannot_manage(client, eng):
    creator = make_user(RoleCode.COMPANY_MANAGER)
    project = make_project(creator, eng)
    employee = make_user(RoleCode.EMPLOYEE)
    Participation.objects.create(project=project, user=employee)
    client.force_login(employee)
    response = client.post(
        reverse("projects:status", args=[project.pk]), {"status": "ACTIVE"}
    )
    assert response.status_code == HTTPStatus.FORBIDDEN


def test_pages_render(client, eng):
    creator = make_user(RoleCode.COMPANY_MANAGER)
    project = make_project(creator, eng)
    client.force_login(creator)
    for url in [
        reverse("projects:list"),
        reverse("projects:create"),
        project.get_absolute_url(),
        reverse("projects:update", args=[project.pk]),
    ]:
        assert client.get(url).status_code == HTTPStatus.OK
