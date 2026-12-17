from internship_management.projects import access as project_access
from internship_management.tasks import access as task_access
from utils.enum import RoleCode


def can_use_space(user, space) -> bool:
    """FR-035, FR-036: only authorised participants read and write."""
    if space.__class__.__name__ == "Project":
        return project_access.can_view(user, space)
    return task_access.can_view(user, space)


def can_download(user, attachment) -> bool:
    if user.is_superuser:
        return True
    if attachment.message_id:
        return can_use_space(user, attachment.message.space)
    if attachment.daily_report_id:
        report = attachment.daily_report
        return user.pk in (report.author_id, report.recipient_id) or (
            user.role.code == RoleCode.COMPANY_MANAGER
        )
    return task_access.can_view(user, attachment.task_submission.task)


def mentionable_users(space):
    from internship_management.users.models import User  # noqa: PLC0415

    if space.__class__.__name__ == "Project":
        project = space
    else:
        project = space.project
    users = User.objects.filter(is_active=True)
    if project is not None:
        ids = set(
            project.participations.filter(left_on__isnull=True).values_list(
                "user_id",
                flat=True,
            ),
        )
        ids |= {project.created_by_id, project.coordinator_id}
        if space is not project:
            ids |= {space.validator_id, space.created_by_id}
        return users.filter(pk__in=ids)
    ids = set(
        task_access.assignable_users(department=space.department).values_list(
            "pk", flat=True
        )
    )
    ids |= {space.validator_id, space.created_by_id}
    return users.filter(pk__in=ids)
