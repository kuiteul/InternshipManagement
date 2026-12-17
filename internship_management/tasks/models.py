"""Tasks and their life cycle (FR-020 to FR-034).

Every change of state goes through a method of `Task`, which also writes a
`TaskEvent`, so the history (FR-034) cannot be skipped.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel
from utils.enum import AssignmentEndReason
from utils.enum import DeadlineDecision
from utils.enum import ReopenDecision
from utils.enum import ReviewDecision
from utils.enum import TaskEventType
from utils.enum import TaskStatus

OPEN_STATUSES = [
    TaskStatus.TODO,
    TaskStatus.IN_PROGRESS,
    TaskStatus.SUBMITTED,
    TaskStatus.REJECTED,
]


class TaskQuerySet(models.QuerySet):
    def open(self):
        return self.filter(status__in=OPEN_STATUSES)

    def overdue(self, now=None):
        """FR-033: incomplete tasks whose confirmed deadline has passed."""
        now = now or timezone.now()
        return self.open().filter(confirmed_deadline__lt=now)

    def assigned_to(self, user):
        return self.filter(assignments__assignee=user, assignments__is_current=True)


class Task(BaseModel):
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="tasks",
        verbose_name=_("project"),
    )
    department = models.ForeignKey(
        "organization.Department",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="tasks",
        verbose_name=_("department"),
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="subtasks",
        verbose_name=_("parent task"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_tasks",
        verbose_name=_("created by"),
    )
    validator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="tasks_to_validate",
        verbose_name=_("validator"),
    )
    title = models.CharField(_("title"), max_length=200)
    description = models.TextField(_("description"), blank=True, default="")
    weight = models.PositiveSmallIntegerField(
        _("importance weight"),
        default=1,
        help_text=_("From 1 (minor) to 10 (critical). Used for project progress."),
    )
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=TaskStatus.choices,
        default=TaskStatus.TODO,
    )
    progress_percent = models.PositiveSmallIntegerField(_("progress (%)"), default=0)
    confirmed_deadline = models.DateTimeField(
        _("confirmed deadline"), null=True, blank=True
    )
    submitted_at = models.DateTimeField(_("submitted at"), null=True, blank=True)
    validated_at = models.DateTimeField(_("validated at"), null=True, blank=True)
    cancelled_at = models.DateTimeField(_("cancelled at"), null=True, blank=True)
    cancel_reason = models.TextField(_("cancellation reason"), blank=True, default="")

    objects = TaskQuerySet.as_manager()

    class Meta(BaseModel.Meta):
        db_table = "tasks"
        verbose_name = _("task")
        verbose_name_plural = _("tasks")
        constraints = [
            models.CheckConstraint(
                condition=Q(project__isnull=False, department__isnull=True)
                | Q(project__isnull=True, department__isnull=False),
                name="tasks_project_xor_department",
            ),
            models.CheckConstraint(
                condition=Q(weight__gte=1, weight__lte=10),
                name="tasks_weight_range",
            ),
            models.CheckConstraint(
                condition=Q(progress_percent__gte=0, progress_percent__lte=100),
                name="tasks_progress_range",
            ),
            models.CheckConstraint(
                condition=Q(status=TaskStatus.CANCELLED, cancelled_at__isnull=False)
                | (~Q(status=TaskStatus.CANCELLED) & Q(cancelled_at__isnull=True)),
                name="tasks_cancelled_at",
            ),
            models.CheckConstraint(
                condition=~Q(status=TaskStatus.CANCELLED) | ~Q(cancel_reason=""),
                name="tasks_cancel_reason",
            ),
            models.CheckConstraint(
                condition=Q(parent__isnull=True) | ~Q(parent=models.F("id")),
                name="tasks_not_own_parent",
            ),
        ]
        indexes = [
            models.Index(
                fields=["confirmed_deadline"],
                condition=~Q(status__in=[TaskStatus.VALIDATED, TaskStatus.CANCELLED]),
                name="tasks_overdue",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("tasks:detail", kwargs={"task_id": self.pk})

    # Read helpers ----------------------------------------------------------

    @property
    def scope_label(self) -> str:
        return str(self.project or self.department)

    @property
    def is_open(self) -> bool:
        return self.status in OPEN_STATUSES

    @property
    def is_overdue(self) -> bool:
        return bool(
            self.is_open
            and self.confirmed_deadline
            and self.confirmed_deadline < timezone.now(),
        )

    @property
    def current_assignment(self):
        return (
            self.assignments.filter(is_current=True).select_related("assignee").first()
        )

    @property
    def assignee(self):
        assignment = self.current_assignment
        return assignment.assignee if assignment else None

    def pending_submission(self):
        return self.submissions.filter(decision=ReviewDecision.PENDING).first()

    def pending_proposal(self):
        return self.deadline_proposals.filter(decision=DeadlineDecision.PENDING).first()

    def pending_reopen(self):
        return self.reopen_requests.filter(decision=ReopenDecision.PENDING).first()

    # Life cycle --------------------------------------------------------------

    def log(self, actor, event_type, description="", progress=None) -> TaskEvent:
        return TaskEvent.objects.create(
            task=self,
            actor=actor,
            event_type=event_type,
            description=description,
            progress_percent=progress,
        )

    def _touch(self, by, *fields) -> None:
        self.updated_by = by
        self.save(update_fields=[*fields, "updated_by", "updated_at"])

    @transaction.atomic
    def assign(self, assignee, by) -> TaskAssignment:
        """FR-021, FR-031: assign, or reassign while keeping the earlier record."""
        if not self.is_open:
            raise ValidationError(_("Only an open task can be assigned."))
        if not assignee.is_active:
            raise ValidationError(_("This account is deactivated."))
        previous = self.current_assignment
        if previous and previous.assignee_id == assignee.pk:
            raise ValidationError(_("This person is already assigned."))
        if previous:
            previous.end(AssignmentEndReason.REASSIGNED, by=by)
        assignment = TaskAssignment.objects.create(
            task=self,
            assignee=assignee,
            assigned_by=by,
            created_by=by,
            updated_by=by,
        )
        if previous:
            self.log(by, TaskEventType.REASSIGNED, f"{previous.assignee} -> {assignee}")
        else:
            self.log(by, TaskEventType.ASSIGNED, str(assignee))
        return assignment

    @transaction.atomic
    def propose_deadline(
        self, by, deadline=None, hours=None, justification=""
    ) -> DeadlineProposal:
        """FR-024: the assignee proposes a deadline or a duration."""
        if by != self.assignee:
            raise ValidationError(_("Only the assigned person can propose a deadline."))
        if deadline is None and not hours:
            raise ValidationError(_("Give a deadline or a duration in hours."))
        if self.pending_proposal():
            raise ValidationError(_("A proposal is already waiting for a decision."))
        proposal = DeadlineProposal.objects.create(
            task=self,
            proposed_by=by,
            proposed_deadline=deadline,
            proposed_duration_hours=hours,
            justification=justification,
            created_by=by,
            updated_by=by,
        )
        self.log(by, TaskEventType.DEADLINE_PROPOSED, proposal.summary())
        return proposal

    @transaction.atomic
    def decide_proposal(
        self, proposal, by, decision, deadline=None, comment=""
    ) -> None:
        """FR-025, FR-026: accept, modify or ask for a new proposal."""
        if proposal.decision != DeadlineDecision.PENDING:
            raise ValidationError(_("This proposal was already decided."))
        if decision == DeadlineDecision.ACCEPTED:
            deadline = proposal.resolved_deadline()
        elif decision == DeadlineDecision.MODIFIED and deadline is None:
            raise ValidationError(_("Give the deadline you decide."))
        elif decision == DeadlineDecision.NEW_PROPOSAL_REQUESTED:
            deadline = None
        proposal.decision = decision
        proposal.decided_by = by
        proposal.decided_deadline = deadline
        proposal.decision_comment = comment
        proposal.decided_at = timezone.now()
        proposal.updated_by = by
        proposal.save()
        if deadline is not None:
            self.confirmed_deadline = deadline
            self._touch(by, "confirmed_deadline")
            self.log(by, TaskEventType.DEADLINE_CONFIRMED, f"{deadline:%Y-%m-%d %H:%M}")

    def change_deadline(self, by, deadline, comment="") -> None:
        old = self.confirmed_deadline
        self.confirmed_deadline = deadline
        self._touch(by, "confirmed_deadline")
        before = f"{old:%Y-%m-%d %H:%M}" if old else "-"
        self.log(
            by,
            TaskEventType.DEADLINE_CHANGED,
            f"{before} -> {deadline:%Y-%m-%d %H:%M}. {comment}",
        )

    def update_progress(self, by, percent: int) -> None:
        """FR-027."""
        if by != self.assignee:
            raise ValidationError(_("Only the assigned person can update progress."))
        if self.status not in (
            TaskStatus.TODO,
            TaskStatus.IN_PROGRESS,
            TaskStatus.REJECTED,
        ):
            raise ValidationError(_("Progress cannot change at this stage."))
        if not 0 <= percent <= 100:  # noqa: PLR2004
            raise ValidationError(_("Progress must be between 0 and 100."))
        self.progress_percent = percent
        self.status = TaskStatus.IN_PROGRESS
        self._touch(by, "progress_percent", "status")
        self.log(by, TaskEventType.PROGRESS_UPDATED, progress=percent)

    @transaction.atomic
    def submit(self, by, comment="") -> TaskSubmission:
        """FR-027: send completed work to the validator."""
        if by != self.assignee:
            raise ValidationError(_("Only the assigned person can submit the work."))
        if self.status not in (
            TaskStatus.TODO,
            TaskStatus.IN_PROGRESS,
            TaskStatus.REJECTED,
        ):
            raise ValidationError(_("This task cannot be submitted now."))
        submission = TaskSubmission.objects.create(
            task=self,
            submitted_by=by,
            comment=comment,
            created_by=by,
            updated_by=by,
        )
        self.status = TaskStatus.SUBMITTED
        self.submitted_at = submission.submitted_at
        self._touch(by, "status", "submitted_at")
        self.log(by, TaskEventType.SUBMITTED, comment)
        return submission

    @transaction.atomic
    def review(self, submission, by, *, validate: bool, reason="") -> None:
        """FR-028, FR-029: the validator validates, or rejects with a reason."""
        if by != self.validator and not by.is_superuser:
            raise ValidationError(_("Only the validator of this task can review it."))
        if submission.decision != ReviewDecision.PENDING:
            raise ValidationError(_("This submission was already reviewed."))
        if not validate and not reason.strip():
            raise ValidationError(_("Give the reason for the corrections."))
        now = timezone.now()
        submission.decision = (
            ReviewDecision.VALIDATED if validate else ReviewDecision.REJECTED
        )
        submission.rejection_reason = "" if validate else reason
        submission.reviewed_by = by
        submission.decided_at = now
        submission.updated_by = by
        submission.save()
        if validate:
            self.status = TaskStatus.VALIDATED
            self.progress_percent = 100
            self.validated_at = now
            self._touch(by, "status", "progress_percent", "validated_at")
            assignment = self.current_assignment
            if assignment:
                assignment.end(AssignmentEndReason.COMPLETED, by=by)
            self.log(by, TaskEventType.VALIDATED, progress=100)
        else:
            self.status = TaskStatus.REJECTED
            self._touch(by, "status")
            self.log(by, TaskEventType.REJECTED, reason)

    def request_reopen(self, by, reason) -> ReopenRequest:
        """FR-030."""
        if self.status != TaskStatus.VALIDATED:
            raise ValidationError(_("Only a validated task can be reopened."))
        if not reason.strip():
            raise ValidationError(_("Give a reason."))
        if self.pending_reopen():
            raise ValidationError(_("A reopening request is already waiting."))
        request = ReopenRequest.objects.create(
            task=self,
            requested_by=by,
            reason=reason,
            created_by=by,
            updated_by=by,
        )
        self.log(by, TaskEventType.REOPEN_REQUESTED, reason)
        return request

    @transaction.atomic
    def decide_reopen(self, request, by, *, approve: bool, comment="") -> None:
        if request.decision != ReopenDecision.PENDING:
            raise ValidationError(_("This request was already decided."))
        request.decision = (
            ReopenDecision.APPROVED if approve else ReopenDecision.REFUSED
        )
        request.decided_by = by
        request.decision_comment = comment
        request.decided_at = timezone.now()
        request.updated_by = by
        request.save()
        if approve:
            self.status = TaskStatus.IN_PROGRESS
            self.validated_at = None
            self._touch(by, "status", "validated_at")
            last = self.assignments.order_by("-assigned_at").first()
            if last and not last.is_current:
                TaskAssignment.objects.create(
                    task=self,
                    assignee=last.assignee,
                    assigned_by=by,
                    created_by=by,
                    updated_by=by,
                )
            self.log(by, TaskEventType.REOPENED, comment)

    @transaction.atomic
    def cancel(self, by, reason) -> None:
        """FR-032."""
        if not self.is_open:
            raise ValidationError(_("This task is already closed."))
        if not reason.strip():
            raise ValidationError(_("Give the reason for the cancellation."))
        self.status = TaskStatus.CANCELLED
        self.cancelled_at = timezone.now()
        self.cancel_reason = reason
        self._touch(by, "status", "cancelled_at", "cancel_reason")
        assignment = self.current_assignment
        if assignment:
            assignment.end(AssignmentEndReason.CANCELLED, by=by)
        self.log(by, TaskEventType.CANCELLED, reason)


class TaskAssignment(BaseModel):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="assignments")
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="task_assignments",
        verbose_name=_("assignee"),
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="task_assignments_given",
        verbose_name=_("assigned by"),
    )
    assigned_at = models.DateTimeField(_("assigned at"), default=timezone.now)
    ended_at = models.DateTimeField(_("ended at"), null=True, blank=True)
    end_reason = models.CharField(
        _("end reason"),
        max_length=20,
        choices=AssignmentEndReason.choices,
        null=True,
        blank=True,
    )
    is_current = models.BooleanField(_("current"), default=True)

    class Meta(BaseModel.Meta):
        db_table = "task_assignments"
        ordering = ["-assigned_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(is_current=True, ended_at__isnull=True)
                | Q(is_current=False, ended_at__isnull=False),
                name="task_assignments_current_open",
            ),
            models.UniqueConstraint(
                fields=["task"],
                condition=Q(is_current=True, is_deleted=False),
                name="task_assignments_one_current",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.task} -> {self.assignee}"

    def end(self, reason, by=None) -> None:
        self.is_current = False
        self.ended_at = timezone.now()
        self.end_reason = reason
        self.updated_by = by
        self.save(
            update_fields=[
                "is_current",
                "ended_at",
                "end_reason",
                "updated_by",
                "updated_at",
            ]
        )


class DeadlineProposal(BaseModel):
    task = models.ForeignKey(
        Task, on_delete=models.CASCADE, related_name="deadline_proposals"
    )
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="deadline_proposals",
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="deadline_decisions",
    )
    proposed_deadline = models.DateTimeField(
        _("proposed deadline"), null=True, blank=True
    )
    proposed_duration_hours = models.PositiveIntegerField(
        _("proposed duration (hours)"),
        null=True,
        blank=True,
    )
    justification = models.TextField(_("justification"), blank=True, default="")
    proposed_at = models.DateTimeField(_("proposed at"), default=timezone.now)
    decision = models.CharField(
        _("decision"),
        max_length=30,
        choices=DeadlineDecision.choices,
        default=DeadlineDecision.PENDING,
    )
    decided_deadline = models.DateTimeField(
        _("decided deadline"), null=True, blank=True
    )
    decision_comment = models.TextField(_("comment"), blank=True, default="")
    decided_at = models.DateTimeField(_("decided at"), null=True, blank=True)

    class Meta(BaseModel.Meta):
        db_table = "deadline_proposals"
        ordering = ["-proposed_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(proposed_deadline__isnull=False)
                | Q(proposed_duration_hours__isnull=False),
                name="deadline_proposals_has_value",
            ),
            models.CheckConstraint(
                condition=Q(decision=DeadlineDecision.PENDING, decided_at__isnull=True)
                | (~Q(decision=DeadlineDecision.PENDING) & Q(decided_at__isnull=False)),
                name="deadline_proposals_decided_at",
            ),
            models.CheckConstraint(
                condition=~Q(
                    decision__in=[DeadlineDecision.ACCEPTED, DeadlineDecision.MODIFIED]
                )
                | Q(decided_deadline__isnull=False),
                name="deadline_proposals_decided_deadline",
            ),
        ]

    def __str__(self) -> str:
        return self.summary()

    def summary(self) -> str:
        if self.proposed_deadline:
            return f"{self.proposed_deadline:%Y-%m-%d %H:%M}"
        return f"{self.proposed_duration_hours} h"

    def resolved_deadline(self):
        if self.proposed_deadline:
            return self.proposed_deadline
        return self.proposed_at + timedelta(hours=self.proposed_duration_hours)


class TaskSubmission(BaseModel):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="submissions")
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="task_submissions",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="task_reviews",
    )
    comment = models.TextField(_("comment"), blank=True, default="")
    submitted_at = models.DateTimeField(_("submitted at"), default=timezone.now)
    decision = models.CharField(
        _("decision"),
        max_length=20,
        choices=ReviewDecision.choices,
        default=ReviewDecision.PENDING,
    )
    rejection_reason = models.TextField(_("rejection reason"), blank=True, default="")
    decided_at = models.DateTimeField(_("decided at"), null=True, blank=True)

    class Meta(BaseModel.Meta):
        db_table = "task_submissions"
        ordering = ["-submitted_at"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(decision=ReviewDecision.REJECTED)
                | ~Q(rejection_reason=""),
                name="task_submissions_rejection_reason",
            ),
            models.CheckConstraint(
                condition=Q(decision=ReviewDecision.PENDING, decided_at__isnull=True)
                | (~Q(decision=ReviewDecision.PENDING) & Q(decided_at__isnull=False)),
                name="task_submissions_decided_at",
            ),
            models.UniqueConstraint(
                fields=["task"],
                condition=Q(decision=ReviewDecision.PENDING, is_deleted=False),
                name="task_submissions_one_pending",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.task} ({self.get_decision_display()})"


class ReopenRequest(BaseModel):
    task = models.ForeignKey(
        Task, on_delete=models.CASCADE, related_name="reopen_requests"
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reopen_requests",
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reopen_decisions",
    )
    reason = models.TextField(_("reason"))
    requested_at = models.DateTimeField(_("requested at"), default=timezone.now)
    decision = models.CharField(
        _("decision"),
        max_length=20,
        choices=ReopenDecision.choices,
        default=ReopenDecision.PENDING,
    )
    decision_comment = models.TextField(_("comment"), blank=True, default="")
    decided_at = models.DateTimeField(_("decided at"), null=True, blank=True)

    class Meta(BaseModel.Meta):
        db_table = "reopen_requests"
        ordering = ["-requested_at"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(reason=""), name="reopen_requests_reason"
            ),
            models.CheckConstraint(
                condition=Q(decision=ReopenDecision.PENDING, decided_at__isnull=True)
                | (~Q(decision=ReopenDecision.PENDING) & Q(decided_at__isnull=False)),
                name="reopen_requests_decided_at",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.task} ({self.get_decision_display()})"


class TaskEvent(models.Model):
    """FR-034: append-only history of a task."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="events")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="task_events",
    )
    event_type = models.CharField(
        _("event"), max_length=30, choices=TaskEventType.choices
    )
    description = models.TextField(_("description"), blank=True, default="")
    progress_percent = models.PositiveSmallIntegerField(null=True, blank=True)
    occurred_at = models.DateTimeField(_("occurred at"), default=timezone.now)

    class Meta:
        db_table = "task_events"
        ordering = ["occurred_at"]
        indexes = [
            models.Index(fields=["task", "occurred_at"], name="task_events_timeline")
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(progress_percent__isnull=True)
                | Q(progress_percent__gte=0, progress_percent__lte=100),
                name="task_events_progress_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.task} {self.event_type}"


def project_progress(project) -> int:
    """FR-018: weighted share of validated top-level tasks (cancelled ones excluded)."""
    tasks = project.tasks.filter(parent__isnull=True).exclude(
        status=TaskStatus.CANCELLED
    )
    total = 0
    done = 0
    for weight, status in tasks.values_list("weight", "status"):
        total += weight
        if status == TaskStatus.VALIDATED:
            done += weight
    return round(done * 100 / total) if total else 0
