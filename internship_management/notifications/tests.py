from datetime import date
from http import HTTPStatus

import pytest
from django.urls import reverse

from internship_management.discussions.models import Message
from internship_management.notifications.models import Notification
from internship_management.organization.models import Department
from internship_management.projects.models import Participation
from internship_management.projects.models import Project
from internship_management.reports.models import DailyReport
from internship_management.tasks.models import Task
from internship_management.training.models import Assignment
from internship_management.training.models import Group
from internship_management.training.models import Module
from internship_management.training.models import Speciality
from internship_management.training.models import TrainingProgram
from internship_management.users.models import Role
from internship_management.users.tests.factories import UserFactory
from utils.enum import AssignmentStatus
from utils.enum import FeedbackKind
from utils.enum import NotificationType
from utils.enum import RoleCode
from utils.enum import TaskEventType
from utils.enum import TrainingProgramStatus

pytestmark = pytest.mark.django_db


def make_user(role):
    return UserFactory.create(role=Role.get(role))


@pytest.fixture
def setup():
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
    employee = make_user(RoleCode.EMPLOYEE)
    Participation.objects.create(project=project, user=employee)
    task = Task.objects.create(
        project=project, created_by=manager, validator=manager, title="Landing page"
    )
    task.log(manager, TaskEventType.CREATED)
    return {
        "eng": eng,
        "manager": manager,
        "project": project,
        "employee": employee,
        "task": task,
    }


def types_for(user):
    return list(
        Notification.objects.filter(recipient=user).values_list("type", flat=True)
    )


def test_task_life_cycle_notifies_the_right_people(setup):
    s = setup
    task = s["task"]
    task.assign(s["employee"], by=s["manager"])
    assert types_for(s["employee"]) == [NotificationType.TASK_ASSIGNED]
    proposal = task.propose_deadline(s["employee"], hours=8, justification="One day")
    assert NotificationType.DEADLINE_PROPOSED in types_for(s["manager"])
    task.decide_proposal(proposal, s["manager"], "ACCEPTED")
    assert NotificationType.DEADLINE_CONFIRMED in types_for(s["employee"])
    submission = task.submit(s["employee"], "Done")
    assert NotificationType.WORK_SUBMITTED in types_for(s["manager"])
    task.review(submission, s["manager"], validate=True)
    assert NotificationType.WORK_REVIEWED in types_for(s["employee"])
    assert all(n.link == task.get_absolute_url() for n in Notification.objects.all())


def test_mentions_and_reports(setup):
    s = setup
    message = Message.objects.create(
        author=s["employee"], project=s["project"], body="Look @manager"
    )
    message.mentions.set([s["manager"], s["employee"]])
    assert types_for(s["manager"]) == [NotificationType.MENTIONED]
    assert types_for(s["employee"]) == []
    report = DailyReport.objects.create(
        author=s["employee"],
        recipient=s["manager"],
        project=s["project"],
        report_date=date(2026, 12, 17),
        completed_activities="Hero section",
    )
    assert NotificationType.REPORT_RECEIVED not in types_for(s["manager"])
    report.submit()
    assert NotificationType.REPORT_RECEIVED in types_for(s["manager"])
    report.add_feedback(
        s["manager"], FeedbackKind.CLARIFICATION_REQUEST, "Which browser?"
    )
    assert NotificationType.REPORT_FEEDBACK in types_for(s["employee"])


def test_training_submission_notifies_supervisors_then_intern(setup):
    s = setup
    speciality = Speciality.objects.create(department=s["eng"], name="Web")
    group = Group.objects.create(speciality=speciality, name="Cohort")
    group.add_supervisor(s["employee"], by=s["manager"])
    intern = make_user(RoleCode.INTERN)
    group.enroll(intern, by=s["manager"])
    program = TrainingProgram.objects.create(
        group=group,
        designer=s["employee"],
        title="Basics",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 2, 1),
        status=TrainingProgramStatus.ACTIVE,
    )
    module = Module.objects.create(program=program, title="One", status="PUBLISHED")
    assignment = Assignment.objects.create(
        module=module,
        title="Exercise",
        instructions="Do it",
        status=AssignmentStatus.PUBLISHED,
    )
    submission = assignment.submit(intern, link="https://example.com")
    assert NotificationType.WORK_SUBMITTED in types_for(s["employee"])
    submission.review(s["employee"], validated=True)
    assert types_for(intern) == [NotificationType.WORK_REVIEWED]


def test_open_marks_read_and_follows_link(client, setup):
    s = setup
    s["task"].assign(s["employee"], by=s["manager"])
    notification = Notification.objects.get(recipient=s["employee"])
    client.force_login(s["employee"])
    page = client.get(reverse("notifications:list"))
    assert page.status_code == HTTPStatus.OK
    assert page.context["unread_notifications"] == 1
    response = client.post(reverse("notifications:open", args=[notification.pk]))
    assert response.url == s["task"].get_absolute_url()
    notification.refresh_from_db()
    assert notification.is_read
    client.force_login(s["manager"])
    response = client.post(reverse("notifications:open", args=[notification.pk]))
    assert response.status_code == HTTPStatus.NOT_FOUND


def test_read_all(client, setup):
    s = setup
    s["task"].assign(s["employee"], by=s["manager"])
    client.force_login(s["employee"])
    client.post(reverse("notifications:read_all"))
    assert not Notification.objects.unread().exists()
