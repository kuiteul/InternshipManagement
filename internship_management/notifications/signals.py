"""Turn business events into notifications (FR-044)."""

from django.db.models.signals import m2m_changed
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils.translation import gettext as _

from internship_management.discussions.models import Message
from internship_management.organization.models import Invitation
from internship_management.reports.models import DailyReport
from internship_management.reports.models import ReportFeedback
from internship_management.tasks.models import TaskEvent
from internship_management.training.models import AssignmentSubmission
from utils.enum import FeedbackKind
from utils.enum import NotificationType
from utils.enum import SubmissionStatus
from utils.enum import TaskEventType

from .services import notify

TASK_EVENTS = {
    TaskEventType.ASSIGNED: (
        "assignee",
        NotificationType.TASK_ASSIGNED,
        "New task: %(task)s",
    ),
    TaskEventType.REASSIGNED: (
        "assignee",
        NotificationType.TASK_ASSIGNED,
        "New task: %(task)s",
    ),
    TaskEventType.DEADLINE_PROPOSED: (
        "validator",
        NotificationType.DEADLINE_PROPOSED,
        "Deadline proposed: %(task)s",
    ),
    TaskEventType.DEADLINE_CONFIRMED: (
        "assignee",
        NotificationType.DEADLINE_CONFIRMED,
        "Deadline confirmed: %(task)s",
    ),
    TaskEventType.DEADLINE_CHANGED: (
        "assignee",
        NotificationType.DEADLINE_CONFIRMED,
        "Deadline changed: %(task)s",
    ),
    TaskEventType.SUBMITTED: (
        "validator",
        NotificationType.WORK_SUBMITTED,
        "Work to review: %(task)s",
    ),
    TaskEventType.VALIDATED: (
        "assignee",
        NotificationType.WORK_REVIEWED,
        "Work validated: %(task)s",
    ),
    TaskEventType.REJECTED: (
        "assignee",
        NotificationType.WORK_REVIEWED,
        "Changes requested: %(task)s",
    ),
}


@receiver(post_save, sender=TaskEvent)
def task_event_notification(sender, instance, created, **kwargs):
    if not created or instance.event_type not in TASK_EVENTS:
        return
    who, kind, title = TASK_EVENTS[instance.event_type]
    task = instance.task
    recipient = getattr(task, who)
    if kind == NotificationType.WORK_REVIEWED:
        # A validated task no longer has a current assignee: tell who submitted.
        last = (
            task.submissions.order_by("-created_at")
            .select_related("submitted_by")
            .first()
        )
        recipient = last.submitted_by if last else recipient
    notify(
        recipient,
        kind,
        _(title) % {"task": task.title},
        instance.description,
        task.get_absolute_url(),
        actor=instance.actor,
    )


@receiver(m2m_changed, sender=Message.mentions.through)
def mention_notification(sender, instance, action, pk_set, **kwargs):
    if action != "post_add" or not isinstance(instance, Message):
        return
    from internship_management.users.models import User  # noqa: PLC0415

    space = instance.space
    for user in User.objects.filter(pk__in=pk_set):
        notify(
            user,
            NotificationType.MENTIONED,
            _("%(name)s mentioned you in %(space)s")
            % {"name": instance.author, "space": space},
            instance.body[:280],
            f"{space.get_absolute_url()}#discussion",
            actor=instance.author,
        )


@receiver(post_save, sender=DailyReport)
def report_notification(sender, instance, created, update_fields=None, **kwargs):
    if (
        not update_fields
        or "submitted_at" not in update_fields
        or instance.submitted_at is None
    ):
        return
    notify(
        instance.recipient,
        NotificationType.REPORT_RECEIVED,
        _("Daily report from %(name)s") % {"name": instance.author},
        instance.completed_activities[:280],
        instance.get_absolute_url(),
        actor=instance.author,
    )


@receiver(post_save, sender=ReportFeedback)
def report_feedback_notification(sender, instance, created, **kwargs):
    if not created:
        return
    report = instance.report
    recipient = (
        report.author if instance.author_id == report.recipient_id else report.recipient
    )
    title = (
        _("Clarification requested on your report")
        if instance.kind == FeedbackKind.CLARIFICATION_REQUEST
        else _("New comment on a daily report")
    )
    notify(
        recipient,
        NotificationType.REPORT_FEEDBACK,
        title,
        instance.message[:280],
        report.get_absolute_url(),
        actor=instance.author,
    )


@receiver(post_save, sender=AssignmentSubmission)
def assignment_submission_notification(sender, instance, created, **kwargs):
    assignment = instance.assignment
    link = assignment.get_absolute_url()
    if instance.status == SubmissionStatus.SUBMITTED:
        for supervision in assignment.module.program.group.active_supervisions():
            notify(
                supervision.supervisor,
                NotificationType.WORK_SUBMITTED,
                _("%(name)s handed in %(title)s")
                % {"name": instance.intern, "title": assignment.title},
                instance.comment[:280],
                link,
                actor=instance.intern,
            )
    elif instance.status in (SubmissionStatus.VALIDATED, SubmissionStatus.REJECTED):
        notify(
            instance.intern,
            NotificationType.WORK_REVIEWED,
            _("%(title)s: %(status)s")
            % {"title": assignment.title, "status": instance.get_status_display()},
            instance.review_comment[:280],
            link,
            actor=instance.reviewed_by,
        )


@receiver(post_save, sender=Invitation)
def invitation_notification(sender, instance, created, update_fields=None, **kwargs):
    if (
        not update_fields
        or "accepted_at" not in update_fields
        or instance.accepted_at is None
    ):
        return
    notify(
        instance.invited_by,
        NotificationType.INVITATION_ACCEPTED,
        _("%(email)s accepted your invitation") % {"email": instance.email},
        _("They now have an account."),
        "",
    )
