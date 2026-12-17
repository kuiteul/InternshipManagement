"""Who may see and manage a project (FR-013, FR-016, FR-017, FR-006)."""

from django.db.models import Q

from utils.enum import RoleCode

from .models import Project


def is_company_wide(user) -> bool:
    return user.is_superuser or user.role.code == RoleCode.COMPANY_MANAGER


def has_project_access(user, code, project) -> bool:
    """`code` granted company-wide, or in one of the project's departments."""
    if not user.is_active:
        return False
    if is_company_wide(user):
        return user.has_access(code)
    departments = list(project.departments.all())
    if not departments:
        return False
    return any(user.has_access(code, department=d) for d in departments)


def can_manage(user, project) -> bool:
    """Edit the project, its participants and its status."""
    if not user.is_active:
        return False
    if project.coordinator_id == user.pk or project.created_by_id == user.pk:
        return True
    return has_project_access(user, "project.update", project)


def can_view(user, project) -> bool:
    if can_manage(user, project):
        return True
    return project.is_participant(user)


def visible_projects(user):
    """FR-017: employees and interns only see projects they take part in."""
    projects = Project.objects.all()
    if is_company_wide(user):
        return projects
    managed = user.managed_departments.all()
    delegated = user.active_delegations().filter(permissions__code="project.update")
    return projects.filter(
        Q(created_by=user)
        | Q(coordinator=user)
        | Q(participations__user=user, participations__left_on__isnull=True)
        | Q(departments__in=managed)
        | Q(departments__in=delegated.values("department")),
    ).distinct()


def creatable_departments(user):
    """Departments in which the user may create a project."""
    from internship_management.organization.models import Department  # noqa: PLC0415

    departments = Department.objects.filter(is_active=True)
    if is_company_wide(user):
        return departments if user.has_access("project.create") else departments.none()
    ids = [d.pk for d in departments if user.has_access("project.create", department=d)]
    return departments.filter(pk__in=ids)
