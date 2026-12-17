from datetime import date
from http import HTTPStatus

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from internship_management.discussions.models import Message
from internship_management.organization.models import Department
from internship_management.projects.models import Participation
from internship_management.projects.models import Project
from internship_management.tasks.models import Task
from internship_management.users.models import Role
from internship_management.users.tests.factories import UserFactory
from utils.enum import RoleCode

pytestmark = pytest.mark.django_db


def make_user(role):
    return UserFactory.create(role=Role.get(role))


@pytest.fixture
def setup(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    eng = Department.objects.create(name="Engineering", code="ENG")
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    eng.appoint_manager(manager)
    project = Project.objects.create(
        created_by=manager,
        title="Website",
        start_date=date(2026, 1, 1),
        target_end_date=date(2026, 12, 31),
    )
    project.departments.add(eng)
    member = make_user(RoleCode.EMPLOYEE)
    Participation.objects.create(project=project, user=member)
    outsider = make_user(RoleCode.EMPLOYEE)
    task = Task.objects.create(
        project=project,
        created_by=manager,
        validator=manager,
        title="Landing page",
    )
    return {
        "manager": manager,
        "project": project,
        "member": member,
        "outsider": outsider,
        "task": task,
    }


def test_participant_posts_with_mention_and_file(client, setup):
    s = setup
    client.force_login(s["member"])
    url = reverse("discussions:post", args=["project", s["project"].pk])
    upload = SimpleUploadedFile("mock.png", b"\x89PNG....", content_type="image/png")
    response = client.post(
        url,
        {"body": "Mock-up ready", "mentions": [s["manager"].pk], "attachment": upload},
    )
    assert response.status_code == HTTPStatus.FOUND
    message = Message.objects.get()
    assert list(message.mentions.all()) == [s["manager"]]
    assert message.attachments.count() == 1
    page = client.get(s["project"].get_absolute_url())
    assert b"Mock-up ready" in page.content


def test_outsider_cannot_post_or_download(client, setup):
    s = setup
    client.force_login(s["member"])
    upload = SimpleUploadedFile("spec.pdf", b"%PDF", content_type="application/pdf")
    client.post(
        reverse("discussions:post", args=["task", s["task"].pk]),
        {"body": "Spec", "attachment": upload},
    )
    attachment = Message.objects.get().attachments.get()
    client.force_login(s["outsider"])
    response = client.post(
        reverse("discussions:post", args=["task", s["task"].pk]),
        {"body": "Hi"},
    )
    assert response.status_code == HTTPStatus.FORBIDDEN
    response = client.get(reverse("discussions:attachment", args=[attachment.pk]))
    assert response.status_code == HTTPStatus.FORBIDDEN


def test_cannot_mention_outsider(client, setup):
    s = setup
    client.force_login(s["member"])
    url = reverse("discussions:post", args=["project", s["project"].pk])
    client.post(url, {"body": "Hello", "mentions": [s["outsider"].pk]})
    assert not Message.objects.exists()
