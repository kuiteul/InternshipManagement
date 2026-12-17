"""Who may see and act on a task (FR-020 to FR-032, FR-006)."""

from django.db.models import Q

from internship_management.projects.access import can_manage as can_manage_project
from internship_management.projects.access import can_view as can_view_project
from internship_management.projects.access import has_project_access
from internship_management.projects.access import is_company_wide
from utils.enum import MembershipStatus

from .models import Task


def _scope_access(user, code, task) -> bool:
    if task.project_id:
        return has_project_access(user, code, task.project)
    return user.has_access(code, department=task.department)


def can_create_in_project(user, project) -> bool:
    if project.is_archived:
        return False
    return can_manage_project(user, project) or has_project_access(
        user, "task.create", project
    )


def can_create_in_department(user, department) -> bool:
    return department.is_active and user.has_access(
        "task.create", department=department
    )


def can_create_subtask(user, parent) -> bool:
    """FR-022: the person responsible for a task can split it."""
    return parent.is_open and (parent.assignee == user or can_manage(user, parent))


def can_manage(user, task) -> bool:
    """Assign, reassign, change the deadline, cancel."""
    if not user.is_active:
        return False
    if user.pk in (task.created_by_id, task.validator_id):
        return True
    if task.parent_id and task.parent.assignee == user:
        return True
    if task.project_id and can_manage_project(user, task.project):
        return True
    return _scope_access(user, "task.assign", task)


def can_decide_reopen(user, task) -> bool:
    return user.pk == task.validator_id or _scope_access(user, "task.reopen", task)


def can_view(user, task) -> bool:
    if can_manage(user, task) or task.assignee == user:
        return True
    if task.assignments.filter(assignee=user).exists():
        return True
    if task.project_id:
        return can_view_project(user, task.project)
    return task.department.memberships.filter(
        user=user,
        status=MembershipStatus.APPROVED,
    ).exists()


def assignable_users(project=None, department=None):
    """People who may receive a task: project participants or department members."""
    from internship_management.users.models import User  # noqa: PLC0415

    users = User.objects.filter(is_active=True)
    if project is not None:
        return users.filter(
            participations__project=project,
            participations__left_on__isnull=True,
        ).distinct()
    return users.filter(
        memberships__department=department,
        memberships__status=MembershipStatus.APPROVED,
    ).distinct()


def visible_tasks(user):
    tasks = Task.objects.select_related("project", "department")
    if is_company_wide(user):
        return tasks
    from internship_management.projects.access import visible_projects  # noqa: PLC0415

    return tasks.filter(
        Q(created_by=user)
        | Q(validator=user)
        | Q(assignments__assignee=user)
        | Q(project__in=visible_projects(user))
        | Q(department__manager=user),
    ).distinct()
