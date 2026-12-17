"""Who may run, supervise and follow intern training."""

from django.db.models import Q

from utils.enum import EnrollmentStatus
from utils.enum import RoleCode

from .models import Group
from .models import Speciality


def is_company_wide(user) -> bool:
    return user.is_superuser or user.role.code == RoleCode.COMPANY_MANAGER


def can_manage_department(user, department) -> bool:
    """Create specialities and groups, enroll interns, appoint supervisors."""
    return user.is_active and user.has_access("training.manage", department=department)


def managed_departments(user):
    from internship_management.organization.models import Department  # noqa: PLC0415

    departments = Department.objects.filter(is_active=True)
    if is_company_wide(user):
        return departments if user.has_access("training.manage") else departments.none()
    return departments.filter(
        pk__in=[d.pk for d in departments if can_manage_department(user, d)],
    )


def can_manage_group(user, group) -> bool:
    return can_manage_department(user, group.department)


def can_design(user, group) -> bool:
    """Build programs, modules, documents and assignments; review submissions."""
    return can_manage_group(user, group) or (
        user.is_active and group.is_supervised_by(user)
    )


def is_enrolled(user, group) -> bool:
    return group.enrollments.filter(
        intern=user,
        status=EnrollmentStatus.ACTIVE,
    ).exists()


def can_view_group(user, group) -> bool:
    return can_design(user, group) or is_enrolled(user, group)


def visible_specialities(user):
    specialities = Speciality.objects.select_related("department")
    if is_company_wide(user):
        return specialities
    return specialities.filter(department__in=managed_departments(user))


def visible_groups(user):
    groups = Group.objects.select_related("speciality__department")
    if is_company_wide(user):
        return groups
    return groups.filter(
        Q(speciality__department__in=managed_departments(user))
        | Q(supervisions__supervisor=user, supervisions__is_active=True)
        | Q(enrollments__intern=user, enrollments__status=EnrollmentStatus.ACTIVE),
    ).distinct()
