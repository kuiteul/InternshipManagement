from datetime import date
from datetime import timedelta
from http import HTTPStatus

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from internship_management.organization.models import Department
from internship_management.training.models import Assignment
from internship_management.training.models import AssignmentSubmission
from internship_management.training.models import Document
from internship_management.training.models import Enrollment
from internship_management.training.models import Group
from internship_management.training.models import Module
from internship_management.training.models import Speciality
from internship_management.training.models import TrainingProgram
from internship_management.users.models import Role
from internship_management.users.tests.factories import UserFactory
from utils.enum import AssignmentStatus
from utils.enum import EnrollmentStatus
from utils.enum import ModuleStatus
from utils.enum import RoleCode
from utils.enum import SubmissionStatus
from utils.enum import TrainingProgramStatus

pytestmark = pytest.mark.django_db


def make_user(role):
    return UserFactory.create(role=Role.get(role))


@pytest.fixture
def setup(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    eng = Department.objects.create(name="Engineering", code="ENG")
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    eng.appoint_manager(manager)
    speciality = Speciality.objects.create(department=eng, name="Web development")
    group = Group.objects.create(speciality=speciality, name="Cohort 2026")
    supervisor = make_user(RoleCode.EMPLOYEE)
    group.add_supervisor(supervisor, by=manager)
    intern = make_user(RoleCode.INTERN)
    group.enroll(intern, by=manager)
    return {
        "eng": eng,
        "manager": manager,
        "speciality": speciality,
        "group": group,
        "supervisor": supervisor,
        "intern": intern,
    }


def build_program(s, *, publish=True):
    program = TrainingProgram.objects.create(
        group=s["group"],
        designer=s["supervisor"],
        title="Django basics",
        start_date=date(2026, 1, 5),
        end_date=date(2026, 3, 31),
    )
    module = Module.objects.create(program=program, title="Models", position=0)
    document = Document.objects.create(
        module=module,
        title="Reading",
        content="Read the docs",
    )
    assignment = Assignment.objects.create(
        module=module,
        title="Blog models",
        instructions="Write models",
    )
    if publish:
        program.set_status(TrainingProgramStatus.ACTIVE, by=s["supervisor"])
        module.publish(by=s["supervisor"])
        document.publish(by=s["supervisor"])
        assignment.set_status(AssignmentStatus.PUBLISHED, by=s["supervisor"])
    return program, module, document, assignment


def test_one_active_enrollment_per_intern(setup):
    s = setup
    other = Group.objects.create(speciality=s["speciality"], name="Cohort B")
    with pytest.raises(ValidationError):
        other.enroll(s["intern"], by=s["manager"])
    with pytest.raises(IntegrityError), transaction.atomic():
        Enrollment.objects.create(intern=s["intern"], group=other)
    enrollment = Enrollment.objects.get(intern=s["intern"])
    enrollment.end(EnrollmentStatus.COMPLETED, by=s["manager"])
    assert enrollment.left_on == timezone.localdate()
    other.enroll(s["intern"], by=s["manager"])


def test_only_interns_enrolled_and_supervisors_need_permission(setup):
    s = setup
    with pytest.raises(ValidationError):
        s["group"].enroll(make_user(RoleCode.EMPLOYEE), by=s["manager"])
    with pytest.raises(ValidationError):
        s["group"].add_supervisor(make_user(RoleCode.INTERN), by=s["manager"])
    with pytest.raises(ValidationError):
        s["group"].add_supervisor(s["supervisor"], by=s["manager"])


def test_submission_review_cycle(setup):
    s = setup
    _, _, _, assignment = build_program(s)
    upload = SimpleUploadedFile("work.zip", b"PK", content_type="application/zip")
    submission = assignment.submit(s["intern"], file=upload, comment="Done")
    assert submission.status == SubmissionStatus.SUBMITTED
    with pytest.raises(ValidationError):
        assignment.submit(s["intern"], link="https://example.com")
    with pytest.raises(ValidationError):
        submission.review(s["supervisor"], validated=False)
    submission.review(s["supervisor"], validated=False, comment="Add tests")
    assert submission.status == SubmissionStatus.REJECTED
    submission = assignment.submit(s["intern"], link="https://example.com/repo")
    assert submission.file == ""
    submission.review(s["supervisor"], validated=True, sticker="EXCELLENT")
    assert submission.status == SubmissionStatus.VALIDATED
    assert AssignmentSubmission.objects.count() == 1


def test_closed_or_draft_assignment_refuses_work(setup):
    s = setup
    _, _, _, assignment = build_program(s, publish=False)
    with pytest.raises(ValidationError):
        assignment.submit(s["intern"], link="https://example.com")
    assignment.set_status(AssignmentStatus.PUBLISHED, by=s["supervisor"])
    assignment.set_status(AssignmentStatus.CLOSED, by=s["supervisor"])
    with pytest.raises(ValidationError):
        assignment.submit(s["intern"], link="https://example.com")


def test_manager_builds_group_through_pages(client, setup):
    s = setup
    client.force_login(s["manager"])
    assert client.get(reverse("training:home")).status_code == HTTPStatus.OK
    response = client.post(
        reverse("training:group_create"),
        {
            "speciality": s["speciality"].pk,
            "name": "Cohort C",
            "created_on": "2026-12-01",
            "is_active": "on",
        },
    )
    group = Group.objects.get(name="Cohort C")
    assert response.status_code == HTTPStatus.FOUND
    intern = make_user(RoleCode.INTERN)
    client.post(
        reverse("training:group_enroll", args=[group.pk]),
        {"intern": intern.pk},
    )
    client.post(
        reverse("training:group_add_supervisor", args=[group.pk]),
        {"supervisor": s["supervisor"].pk},
    )
    assert group.active_enrollments().count() == 1
    assert group.is_supervised_by(s["supervisor"])
    assert client.get(group.get_absolute_url()).status_code == HTTPStatus.OK


def test_supervisor_designs_program_through_pages(client, setup):
    s = setup
    client.force_login(s["supervisor"])
    client.post(
        reverse("training:program_create", args=[s["group"].pk]),
        {"title": "APIs", "start_date": "2026-01-01", "end_date": "2026-02-01"},
    )
    program = TrainingProgram.objects.get(title="APIs")
    assert program.designer == s["supervisor"]
    client.post(reverse("training:module_create", args=[program.pk]), {"title": "REST"})
    client.post(reverse("training:module_create", args=[program.pk]), {"title": "Auth"})
    assert list(program.modules.values_list("position", flat=True)) == [0, 1]
    module = program.modules.first()
    response = client.post(
        reverse("training:document_create", args=[module.pk]),
        {"title": "Empty"},
    )
    assert response.status_code == HTTPStatus.OK
    upload = SimpleUploadedFile("brief.pdf", b"%PDF", content_type="application/pdf")
    client.post(
        reverse("training:assignment_create", args=[module.pk]),
        {"title": "Build an API", "instructions": "Use DRF", "file": upload},
    )
    assignment = Assignment.objects.get(title="Build an API")
    assert client.get(program.get_absolute_url()).status_code == HTTPStatus.OK
    assert client.get(assignment.get_absolute_url()).status_code == HTTPStatus.OK
    assert (
        client.get(
            reverse("training:file", args=["assignment", assignment.pk]),
        ).status_code
        == HTTPStatus.OK
    )


def test_intern_sees_only_published_content(client, setup):
    s = setup
    program, module, document, assignment = build_program(s, publish=False)
    client.force_login(s["intern"])
    assert client.get(reverse("training:home")).status_code == HTTPStatus.FOUND
    assert client.get(program.get_absolute_url()).status_code == HTTPStatus.FORBIDDEN
    program.set_status(TrainingProgramStatus.ACTIVE, by=s["supervisor"])
    page = client.get(program.get_absolute_url())
    assert b"Models" not in page.content
    module.publish(by=s["supervisor"])
    page = client.get(program.get_absolute_url())
    assert b"Models" in page.content
    assert b"Reading" not in page.content
    assert client.get(assignment.get_absolute_url()).status_code == HTTPStatus.FORBIDDEN
    assignment.set_status(AssignmentStatus.PUBLISHED, by=s["supervisor"])
    response = client.post(
        reverse("training:assignment_submit", args=[assignment.pk]),
        {"link": "https://example.com/repo", "comment": "Here"},
    )
    assert response.status_code == HTTPStatus.FOUND
    assert AssignmentSubmission.objects.get().status == SubmissionStatus.SUBMITTED
    assert module.status == ModuleStatus.PUBLISHED


def test_supervisor_reviews_and_outsider_is_blocked(client, setup):
    s = setup
    _, _, _, assignment = build_program(s)
    submission = assignment.submit(s["intern"], link="https://example.com")
    outsider = make_user(RoleCode.EMPLOYEE)
    client.force_login(outsider)
    assert client.get(assignment.get_absolute_url()).status_code == HTTPStatus.FORBIDDEN
    response = client.post(
        reverse("training:submission_review", args=[submission.pk]),
        {"decision": "validate"},
    )
    assert response.status_code == HTTPStatus.FORBIDDEN
    client.force_login(s["supervisor"])
    client.post(
        reverse("training:submission_review", args=[submission.pk]),
        {"decision": "validate", "sticker": "GOOD", "comment": ""},
    )
    submission.refresh_from_db()
    assert submission.status == SubmissionStatus.VALIDATED
    assert submission.sticker == "GOOD"


def test_program_dates_checked(setup):
    s = setup
    program = TrainingProgram(
        group=s["group"],
        designer=s["supervisor"],
        title="Wrong",
        start_date=date(2026, 3, 1),
        end_date=date(2026, 3, 1) - timedelta(days=1),
    )
    with pytest.raises(ValidationError):
        program.full_clean()
