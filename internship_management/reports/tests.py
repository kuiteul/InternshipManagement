from datetime import date
from http import HTTPStatus

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from internship_management.organization.models import Department
from internship_management.organization.models import Membership
from internship_management.projects.models import Participation
from internship_management.projects.models import Project
from internship_management.reports.models import DailyReport
from internship_management.reports.models import default_recipient
from internship_management.tasks.models import Task
from internship_management.users.models import Role
from internship_management.users.tests.factories import UserFactory
from utils.enum import FeedbackKind
from utils.enum import ReportStatus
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
    coordinator = make_user(RoleCode.EMPLOYEE)
    project = Project.objects.create(
        created_by=manager,
        coordinator=coordinator,
        title="Website",
        start_date=date(2026, 1, 1),
        target_end_date=date(2026, 12, 31),
    )
    project.departments.add(eng)
    intern = make_user(RoleCode.INTERN)
    membership = Membership.objects.create(
        user=intern,
        department=eng,
        created_by=intern,
    )
    membership.approve(manager)
    Participation.objects.create(project=project, user=intern)
    task = Task.objects.create(
        project=project,
        created_by=manager,
        validator=manager,
        title="Landing page",
    )
    task.assign(intern, by=manager)
    return {
        "manager": manager,
        "coordinator": coordinator,
        "project": project,
        "intern": intern,
        "task": task,
    }


def test_default_recipient_follows_subject(setup):
    s = setup
    assert default_recipient(s["intern"], task=s["task"]) == s["manager"]
    assert default_recipient(s["intern"], project=s["project"]) == s["coordinator"]
    assert default_recipient(s["intern"]) == s["manager"]
    assert default_recipient(s["manager"]) is None


def report_data(s, **extra):
    data = {
        "subject": f"task:{s['task'].pk}",
        "report_date": "2026-12-17",
        "completed_activities": "Built the hero section",
        "time_spent_minutes": "240",
    }
    data.update(extra)
    return data


def test_intern_sends_report_with_attachment(client, setup):
    s = setup
    client.force_login(s["intern"])
    upload = SimpleUploadedFile(
        "notes.pdf",
        b"%PDF-1.4 test",
        content_type="application/pdf",
    )
    response = client.post(
        reverse("reports:create"),
        {**report_data(s), "attachment": upload, "submit": "1"},
    )
    report = DailyReport.objects.get()
    assert response.status_code == HTTPStatus.FOUND
    assert report.status == ReportStatus.SUBMITTED
    assert report.recipient == s["manager"]
    assert report.submitted_at is not None
    attachment = report.attachments.get()
    assert attachment.file_name == "notes.pdf"

    client.force_login(s["manager"])
    assert client.get(reverse("reports:list")).status_code == HTTPStatus.OK
    assert client.get(report.get_absolute_url()).status_code == HTTPStatus.OK
    download = client.get(reverse("discussions:attachment", args=[attachment.pk]))
    assert download.status_code == HTTPStatus.OK

    client.force_login(s["coordinator"])
    assert client.get(report.get_absolute_url()).status_code == HTTPStatus.FORBIDDEN
    download = client.get(reverse("discussions:attachment", args=[attachment.pk]))
    assert download.status_code == HTTPStatus.FORBIDDEN


def test_draft_stays_private_then_sent(client, setup):
    s = setup
    client.force_login(s["intern"])
    client.post(reverse("reports:create"), {**report_data(s), "draft": "1"})
    report = DailyReport.objects.get()
    assert report.is_draft
    client.force_login(s["manager"])
    assert client.get(report.get_absolute_url()).status_code == HTTPStatus.FORBIDDEN
    client.force_login(s["intern"])
    client.post(
        reverse("reports:update", args=[report.pk]),
        {**report_data(s), "submit": "1"},
    )
    report.refresh_from_db()
    assert report.status == ReportStatus.SUBMITTED


def test_feedback_and_clarification(client, setup):
    s = setup
    client.force_login(s["intern"])
    client.post(reverse("reports:create"), {**report_data(s), "submit": "1"})
    report = DailyReport.objects.get()
    client.force_login(s["manager"])
    client.post(
        reverse("reports:feedback", args=[report.pk]),
        {"kind": FeedbackKind.CLARIFICATION_REQUEST, "message": "Which browser?"},
    )
    report.refresh_from_db()
    assert report.status == ReportStatus.CLARIFICATION_REQUESTED
    client.post(
        reverse("reports:feedback", args=[report.pk]),
        {"kind": FeedbackKind.COMMENT, "message": "Good"},
    )
    report.refresh_from_db()
    assert report.status == ReportStatus.ACKNOWLEDGED
    assert report.feedbacks.count() == 2


def test_rejects_forbidden_file_type(client, setup):
    s = setup
    client.force_login(s["intern"])
    upload = SimpleUploadedFile(
        "run.exe",
        b"MZ",
        content_type="application/octet-stream",
    )
    response = client.post(
        reverse("reports:create"),
        {**report_data(s), "attachment": upload, "submit": "1"},
    )
    assert response.status_code == HTTPStatus.OK
    assert not DailyReport.objects.exists()
