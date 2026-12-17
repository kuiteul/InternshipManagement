"""Daily reports and feedback (FR-038 to FR-042)."""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel
from utils.enum import FeedbackKind
from utils.enum import ReportStatus


def default_recipient(author, task=None, project=None):
    """FR-039: who receives progress information about the work.

    A task report goes to the task's validator, a project report to the
    project coordinator (or its creator), and a general report to the
    manager of the author's primary department.
    """
    candidates = []
    if task is not None:
        candidates += [task.validator, task.created_by]
    if project is not None:
        candidates += [project.coordinator, project.created_by]
    from internship_management.organization.models import Membership  # noqa: PLC0415

    primary = Membership.primary_for(author)
    if primary is not None:
        candidates.append(primary.department.manager)
    for candidate in candidates:
        if candidate is not None and candidate.pk != author.pk and candidate.is_active:
            return candidate
    return None


class DailyReport(BaseModel):
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="daily_reports",
        verbose_name=_("author"),
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="received_reports",
        verbose_name=_("recipient"),
    )
    task = models.ForeignKey(
        "tasks.Task",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="daily_reports",
        verbose_name=_("task"),
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="daily_reports",
        verbose_name=_("project"),
    )
    report_date = models.DateField(_("date"), default=timezone.localdate)
    completed_activities = models.TextField(_("completed activities"))
    reported_progress = models.TextField(_("progress"), blank=True, default="")
    challenges = models.TextField(_("challenges"), blank=True, default="")
    pending_work = models.TextField(_("pending work"), blank=True, default="")
    next_steps = models.TextField(_("next steps"), blank=True, default="")
    time_spent_minutes = models.PositiveIntegerField(
        _("time spent (minutes)"),
        null=True,
        blank=True,
    )
    status = models.CharField(
        _("status"),
        max_length=30,
        choices=ReportStatus.choices,
        default=ReportStatus.DRAFT,
    )
    submitted_at = models.DateTimeField(_("submitted at"), null=True, blank=True)

    class Meta(BaseModel.Meta):
        db_table = "daily_reports"
        ordering = ["-report_date", "-created_at"]
        indexes = [
            models.Index(
                fields=["recipient", "-report_date"],
                name="daily_reports_inbox",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(task__isnull=True) | Q(project__isnull=True),
                name="daily_reports_task_or_project",
            ),
            models.CheckConstraint(
                condition=~Q(author=models.F("recipient")),
                name="daily_reports_not_to_self",
            ),
            models.CheckConstraint(
                condition=Q(time_spent_minutes__isnull=True)
                | Q(time_spent_minutes__gte=0, time_spent_minutes__lte=1440),
                name="daily_reports_time_spent_range",
            ),
            models.CheckConstraint(
                condition=Q(status=ReportStatus.DRAFT) | Q(submitted_at__isnull=False),
                name="daily_reports_submitted_at",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.author} {self.report_date}"

    def get_absolute_url(self) -> str:
        return reverse("reports:detail", kwargs={"report_id": self.pk})

    @property
    def subject(self):
        return self.task or self.project

    @property
    def is_draft(self) -> bool:
        return self.status == ReportStatus.DRAFT

    def submit(self) -> None:
        if not self.is_draft:
            raise ValidationError(_("This report was already submitted."))
        self.status = ReportStatus.SUBMITTED
        self.submitted_at = timezone.now()
        self.save(update_fields=["status", "submitted_at", "updated_at"])

    def add_feedback(self, by, kind, message) -> ReportFeedback:
        """FR-041: comment or ask for clarification; this is not a validation."""
        if by.pk != self.recipient_id and by.pk != self.author_id:
            raise ValidationError(
                _("Only the recipient or the author can answer a report."),
            )
        if self.is_draft:
            raise ValidationError(_("A draft cannot receive feedback."))
        if not message.strip():
            raise ValidationError(_("Write a message."))
        feedback = ReportFeedback.objects.create(
            report=self,
            author=by,
            kind=kind,
            message=message,
            created_by=by,
            updated_by=by,
        )
        if by.pk == self.recipient_id:
            self.status = (
                ReportStatus.CLARIFICATION_REQUESTED
                if kind == FeedbackKind.CLARIFICATION_REQUEST
                else ReportStatus.ACKNOWLEDGED
            )
            self.save(update_fields=["status", "updated_at"])
        return feedback


class ReportFeedback(BaseModel):
    report = models.ForeignKey(
        DailyReport,
        on_delete=models.CASCADE,
        related_name="feedbacks",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="report_feedbacks",
    )
    kind = models.CharField(_("kind"), max_length=30, choices=FeedbackKind.choices)
    message = models.TextField(_("message"))
    given_at = models.DateTimeField(_("given at"), default=timezone.now)

    class Meta(BaseModel.Meta):
        db_table = "report_feedbacks"
        ordering = ["given_at"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(message=""),
                name="report_feedbacks_message",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} on {self.report}"
