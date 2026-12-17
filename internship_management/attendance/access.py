"""Who may record whose attendance (FR-043)."""

from django.db.models import Q

from internship_management.organization.models import Department
from internship_management.users.models import User
from utils.enum import EnrollmentStatus
from utils.enum import MembershipStatus
from utils.enum import RoleCode


def recordable_users(user):
    """People `user` may mark present, late or absent (never themselves)."""
    people = User.objects.filter(is_active=True).exclude(pk=user.pk)
    if user.is_superuser or user.role.code == RoleCode.COMPANY_MANAGER:
        return people.order_by("first_name", "last_name")
    # Department-wide recording: managers of the department, or people with a
    # delegation of attendance.record (company-wide or for that department).
    delegations = user.active_delegations().filter(
        permissions__code="attendance.record"
    )
    departments = Department.objects.filter(is_active=True).filter(
        Q(manager=user) | Q(pk__in=delegations.values("department")),
    )
    if delegations.filter(department__isnull=True).exists():
        departments = Department.objects.filter(is_active=True)
    ids = set(
        people.filter(
            memberships__department__in=departments,
            memberships__status=MembershipStatus.APPROVED,
        ).values_list("pk", flat=True),
    )
    if user.has_access("attendance.record"):
        ids |= set(
            people.filter(
                enrollments__status=EnrollmentStatus.ACTIVE,
                enrollments__group__supervisions__supervisor=user,
                enrollments__group__supervisions__is_active=True,
            ).values_list("pk", flat=True),
        )
    return people.filter(pk__in=ids).order_by("first_name", "last_name")


def can_record(user, person) -> bool:
    return recordable_users(user).filter(pk=person.pk).exists()
