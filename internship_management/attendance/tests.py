from datetime import time
from datetime import timedelta
from http import HTTPStatus

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from internship_management.attendance.access import recordable_users
from internship_management.attendance.models import Attendance
from internship_management.organization.models import Department
from internship_management.organization.models import Membership
from internship_management.training.models import Group
from internship_management.training.models import Speciality
from internship_management.users.models import Role
from internship_management.users.tests.factories import UserFactory
from utils.enum import AttendanceMethod
from utils.enum import AttendanceStatus
from utils.enum import RoleCode

pytestmark = pytest.mark.django_db


def make_user(role):
    return UserFactory.create(role=Role.get(role))


@pytest.fixture
def setup():
    eng = Department.objects.create(name="Engineering", code="ENG")
    manager = make_user(RoleCode.DEPARTMENT_MANAGER)
    eng.appoint_manager(manager)
    employee = make_user(RoleCode.EMPLOYEE)
    membership = Membership.objects.create(
        user=employee, department=eng, created_by=employee
    )
    membership.approve(manager)
    supervisor = make_user(RoleCode.EMPLOYEE)
    group = Group.objects.create(
        speciality=Speciality.objects.create(department=eng, name="Web"), name="Cohort"
    )
    group.add_supervisor(supervisor, by=manager)
    intern = make_user(RoleCode.INTERN)
    group.enroll(intern, by=manager)
    return {
        "manager": manager,
        "employee": employee,
        "supervisor": supervisor,
        "intern": intern,
    }


def local(hour, minute):
    now = timezone.localtime()
    return now.replace(hour=hour, minute=minute, second=0, microsecond=0)


def test_self_check_in_on_time_then_late(setup, settings):
    settings.OWMP_WORKDAY_START = "08:00"
    record = Attendance.check_in_now(setup["employee"], at=local(8, 10))
    assert record.status == AttendanceStatus.PRESENT
    assert record.method == AttendanceMethod.SELF_CHECK_IN
    with pytest.raises(ValidationError):
        Attendance.check_in_now(setup["employee"], at=local(8, 30))
    assert (
        Attendance.check_in_now(setup["intern"], at=local(9, 0)).status
        == AttendanceStatus.LATE
    )
    with pytest.raises(ValidationError):
        record.check_out_now(setup["employee"], at=local(7, 0))
    record.check_out_now(setup["employee"], at=local(17, 30))
    assert record.check_out == time(17, 30)


def test_who_can_record_whom(setup):
    s = setup
    assert set(recordable_users(s["manager"])) == {s["employee"]}
    assert set(recordable_users(s["supervisor"])) == {s["intern"]}
    assert not recordable_users(s["intern"]).exists()


def test_sheet_records_and_corrects(client, setup):
    s = setup
    client.force_login(s["supervisor"])
    assert client.get(reverse("attendance:sheet")).status_code == HTTPStatus.OK
    today = timezone.localdate()
    url = reverse("attendance:record", args=[s["intern"].pk])
    prefix = str(s["intern"].pk)
    client.post(
        url,
        {
            "date": today.isoformat(),
            f"{prefix}-status": "ABSENT",
            f"{prefix}-check_in": "08:00",
        },
    )
    record = Attendance.objects.get(user=s["intern"])
    assert record.status == AttendanceStatus.ABSENT
    assert record.check_in is None
    client.post(
        url,
        {
            "date": today.isoformat(),
            f"{prefix}-status": "LATE",
            f"{prefix}-check_in": "09:10",
        },
    )
    record.refresh_from_db()
    assert record.status == AttendanceStatus.LATE
    assert record.recorded_by == s["supervisor"]
    future = (today + timedelta(days=2)).isoformat()
    client.post(url, {"date": future, f"{prefix}-status": "PRESENT"})
    assert Attendance.objects.count() == 1
    response = client.post(
        reverse("attendance:record", args=[s["employee"].pk]),
        {"date": today.isoformat(), f"{s['employee'].pk}-status": "PRESENT"},
    )
    assert response.status_code == HTTPStatus.FORBIDDEN


def test_intern_pages(client, setup):
    client.force_login(setup["intern"])
    assert client.get(reverse("attendance:home")).status_code == HTTPStatus.OK
    assert client.get(reverse("attendance:sheet")).status_code == HTTPStatus.FORBIDDEN
    client.post(reverse("attendance:check_in"))
    assert Attendance.objects.filter(user=setup["intern"]).exists()
