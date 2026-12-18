from datetime import date
from datetime import timedelta
from http import HTTPStatus

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from internship_management.organization.models import Department
from internship_management.organization.models import Membership
from internship_management.projects.models import Participation
from internship_management.projects.models import Project
from internship_management.tasks.models import Task
from internship_management.users.models import Role
from internship_management.users.tests.factories import UserFactory
from utils.enum import DeadlineDecision
from utils.enum import RoleCode
from utils.enum import TaskEventType
from utils.enum import TaskStatus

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
    intern = make_user(RoleCode.INTERN)
    for user in (employee, intern):
        Participation.objects.create(project=project, user=user)
    return {
        "eng": eng,
        "manager": manager,
        "project": project,
        "employee": employee,
        "intern": intern,
    }


def new_task(s, **kwargs):
    task = Task.objects.create(
        project=s["project"],
        created_by=s["manager"],
        validator=s["manager"],
        title=kwargs.pop("title", "Landing page"),
        **kwargs,
    )
    task.log(s["manager"], TaskEventType.CREATED)
    return task


def test_full_life_cycle_is_recorded(setup):
    s = setup
    task = new_task(s)
    task.assign(s["employee"], by=s["manager"])
    proposal = task.propose_deadline(s["employee"], hours=16, justification="Two days")
    task.decide_proposal(proposal, s["manager"], DeadlineDecision.ACCEPTED)
    assert task.confirmed_deadline == proposal.proposed_at + timedelta(hours=16)
    task.update_progress(s["employee"], 60)
    submission = task.submit(s["employee"], "Done")
    task.review(submission, s["manager"], validate=False, reason="Fix mobile layout")
    assert task.status == TaskStatus.REJECTED
    submission = task.submit(s["employee"], "Fixed")
    task.review(submission, s["manager"], validate=True)
    task.refresh_from_db()
    assert task.status == TaskStatus.VALIDATED
    assert task.progress_percent == 100
    assert task.current_assignment is None
    events = list(task.events.values_list("event_type", flat=True))
    assert events == [
        "CREATED",
        "ASSIGNED",
        "DEADLINE_PROPOSED",
        "DEADLINE_CONFIRMED",
        "PROGRESS_UPDATED",
        "SUBMITTED",
        "REJECTED",
        "SUBMITTED",
        "VALIDATED",
    ]


def test_rejection_needs_a_reason(setup):
    task = new_task(setup)
    task.assign(setup["employee"], by=setup["manager"])
    submission = task.submit(setup["employee"])
    with pytest.raises(ValidationError):
        task.review(submission, setup["manager"], validate=False, reason=" ")


def test_only_the_validator_reviews(setup):
    task = new_task(setup)
    task.assign(setup["employee"], by=setup["manager"])
    submission = task.submit(setup["employee"])
    with pytest.raises(ValidationError):
        task.review(submission, setup["intern"], validate=True)


def test_only_the_assignee_reports_progress(setup):
    task = new_task(setup)
    task.assign(setup["employee"], by=setup["manager"])
    with pytest.raises(ValidationError):
        task.update_progress(setup["intern"], 10)


def test_reassignment_keeps_history(setup):
    task = new_task(setup)
    first = task.assign(setup["employee"], by=setup["manager"])
    task.update_progress(setup["employee"], 40)
    task.assign(setup["intern"], by=setup["manager"])
    first.refresh_from_db()
    assert not first.is_current
    assert first.end_reason == "REASSIGNED"
    assert task.assignee == setup["intern"]
    assert task.progress_percent == 40
    assert task.assignments.count() == 2


def test_modified_and_new_proposal_decisions(setup):
    task = new_task(setup)
    task.assign(setup["employee"], by=setup["manager"])
    proposal = task.propose_deadline(setup["employee"], hours=8)
    task.decide_proposal(
        proposal,
        setup["manager"],
        DeadlineDecision.NEW_PROPOSAL_REQUESTED,
        comment="Too long",
    )
    assert task.confirmed_deadline is None
    proposal = task.propose_deadline(setup["employee"], hours=4)
    decided = timezone.now() + timedelta(days=1)
    task.decide_proposal(
        proposal, setup["manager"], DeadlineDecision.MODIFIED, deadline=decided
    )
    assert task.confirmed_deadline == decided
    assert task.deadline_proposals.count() == 2


def test_reopen_request_and_approval(setup):
    task = new_task(setup)
    task.assign(setup["employee"], by=setup["manager"])
    task.review(task.submit(setup["employee"]), setup["manager"], validate=True)
    request = task.request_reopen(setup["employee"], "Client found a bug")
    task.decide_reopen(request, setup["manager"], approve=True)
    task.refresh_from_db()
    assert task.status == TaskStatus.IN_PROGRESS
    assert task.assignee == setup["employee"]


def test_cancel_needs_reason_and_closes_assignment(setup):
    task = new_task(setup)
    task.assign(setup["employee"], by=setup["manager"])
    with pytest.raises(ValidationError):
        task.cancel(setup["manager"], "")
    task.cancel(setup["manager"], "Out of scope")
    assert task.status == TaskStatus.CANCELLED
    assert task.current_assignment is None


def test_overdue_detection(setup):
    late = new_task(
        setup, title="Late", confirmed_deadline=timezone.now() - timedelta(hours=1)
    )
    new_task(
        setup, title="On time", confirmed_deadline=timezone.now() + timedelta(days=1)
    )
    assert list(Task.objects.overdue()) == [late]
    assert late.is_overdue


def test_weighted_project_progress(setup):
    big = new_task(setup, title="Big", weight=3)
    new_task(setup, title="Small", weight=1)
    big.assign(setup["employee"], by=setup["manager"])
    big.review(big.submit(setup["employee"]), setup["manager"], validate=True)
    assert setup["project"].progress() == 75


# Views ---------------------------------------------------------------------------


def test_manager_creates_and_assigns_a_task(client, setup):
    client.force_login(setup["manager"])
    response = client.post(
        reverse("tasks:create") + f"?project={setup['project'].pk}",
        {
            "title": "API",
            "description": "",
            "weight": 2,
            "validator": str(setup["manager"].pk),
            "assignee": str(setup["employee"].pk),
        },
    )
    task = Task.objects.get(title="API")
    assert response.status_code == HTTPStatus.FOUND
    assert task.assignee == setup["employee"]


def test_employee_creates_subtask_for_intern(client, setup):
    task = new_task(setup)
    task.assign(setup["employee"], by=setup["manager"])
    client.force_login(setup["employee"])
    client.post(
        reverse("tasks:create") + f"?parent={task.pk}",
        {
            "title": "Sub",
            "weight": 1,
            "validator": str(setup["employee"].pk),
            "assignee": str(setup["intern"].pk),
        },
    )
    sub = Task.objects.get(title="Sub")
    assert sub.parent == task
    assert sub.validator == setup["employee"]
    assert sub.assignee == setup["intern"]


def test_participant_cannot_create_project_task(client, setup):
    client.force_login(setup["employee"])
    response = client.get(reverse("tasks:create") + f"?project={setup['project'].pk}")
    assert response.status_code == HTTPStatus.FORBIDDEN


def test_outsider_cannot_see_task(client, setup):
    task = new_task(setup)
    client.force_login(make_user(RoleCode.EMPLOYEE))
    assert client.get(task.get_absolute_url()).status_code == HTTPStatus.FORBIDDEN


def test_actions_through_views(client, setup):
    task = new_task(setup)
    task.assign(setup["employee"], by=setup["manager"])
    client.force_login(setup["employee"])
    client.post(reverse("tasks:action", args=[task.pk, "progress"]), {"percent": 50})
    client.post(reverse("tasks:action", args=[task.pk, "submit"]), {"text": "ok"})
    response = client.post(
        reverse("tasks:action", args=[task.pk, "cancel"]), {"text": "x"}
    )
    assert response.status_code == HTTPStatus.FORBIDDEN
    client.force_login(setup["manager"])
    client.post(
        reverse("tasks:action", args=[task.pk, "review"]), {"decision": "validate"}
    )
    task.refresh_from_db()
    assert task.status == TaskStatus.VALIDATED


def test_department_task_and_pages_render(client, setup):
    member = make_user(RoleCode.EMPLOYEE)
    Membership.objects.create(user=member, department=setup["eng"]).approve(
        by=setup["manager"]
    )
    task = Task.objects.create(
        department=setup["eng"],
        created_by=setup["manager"],
        validator=setup["manager"],
        title="Inventory",
    )
    task.assign(member, by=setup["manager"])
    client.force_login(member)
    assert client.get(reverse("tasks:list")).status_code == HTTPStatus.OK
    assert client.get(task.get_absolute_url()).status_code == HTTPStatus.OK
    client.force_login(setup["manager"])
    assert client.get(task.get_absolute_url()).status_code == HTTPStatus.OK
    assert client.get(setup["project"].get_absolute_url()).status_code == HTTPStatus.OK
    url = reverse("tasks:create") + f"?department={setup['eng'].pk}"
    assert client.get(url).status_code == HTTPStatus.OK


def test_dashboard_lists_deadline_proposals_for_the_validator(client, setup):
    s = setup
    task = new_task(s, title="Footer")
    task.assign(s["intern"], by=s["manager"])
    task.propose_deadline(s["intern"], hours=8, justification="One day")
    client.force_login(s["manager"])
    response = client.get(reverse("users:dashboard"))
    review = next(
        p for p in response.context["panels"] if p["title"] == "Waiting for my review"
    )
    assert [i["label"] for i in review["items"]] == ["Footer"]
    assert review["items"][0]["badge"] == "Deadline proposed"
    assert response.context["stats"][2]["value"] == 1


def test_sidebar_marks_the_current_section(client, setup):
    client.force_login(setup["manager"])
    response = client.get(reverse("tasks:list"))
    html = response.content.decode()
    tasks_link = html.split(f'href="{reverse("tasks:list")}"', 1)[1].split(">", 1)[0]
    assert "dashboard-nav-active" in tasks_link
    assert 'aria-current="page"' in tasks_link
    assert "data-sidebar-open" in html
