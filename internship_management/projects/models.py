"""Projects (FR-013 to FR-019)."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.models import BaseModel
from utils.enum import Priority
from utils.enum import ProjectRole
from utils.enum import ProjectStatus


class Project(BaseModel):
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_projects",
        verbose_name=_("created by"),
    )
    coordinator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="coordinated_projects",
        verbose_name=_("coordinator"),
    )
    title = models.CharField(_("title"), max_length=200)
    objectives = models.TextField(_("objectives"), blank=True, default="")
    description = models.TextField(_("description"), blank=True, default="")
    priority = models.CharField(
        _("priority"),
        max_length=10,
        choices=Priority.choices,
        default=Priority.MEDIUM,
    )
    start_date = models.DateField(_("start date"))
    target_end_date = models.DateField(_("target end date"))
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=ProjectStatus.choices,
        default=ProjectStatus.PLANNED,
    )
    archived_at = models.DateTimeField(_("archived at"), null=True, blank=True)
    departments = models.ManyToManyField(
        "organization.Department",
        through="ProjectDepartment",
        related_name="projects",
        verbose_name=_("responsible departments"),
    )
    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="Participation",
        through_fields=("project", "user"),
        related_name="projects",
        verbose_name=_("participants"),
    )

    class Meta(BaseModel.Meta):
        db_table = "projects"
        verbose_name = _("project")
        verbose_name_plural = _("projects")
        constraints = [
            models.CheckConstraint(
                condition=Q(target_end_date__gte=models.F("start_date")),
                name="projects_dates_ordered",
            ),
            models.CheckConstraint(
                condition=Q(status=ProjectStatus.ARCHIVED, archived_at__isnull=False)
                | (~Q(status=ProjectStatus.ARCHIVED) & Q(archived_at__isnull=True)),
                name="projects_archived_at",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("projects:detail", kwargs={"project_id": self.pk})

    def clean(self) -> None:
        if (
            self.start_date
            and self.target_end_date
            and self.target_end_date < self.start_date
        ):
            raise ValidationError(
                {
                    "target_end_date": _(
                        "The target end date must follow the start date."
                    )
                },
            )

    @property
    def is_archived(self) -> bool:
        return self.status == ProjectStatus.ARCHIVED

    def current_participations(self):
        return self.participations.filter(left_on__isnull=True).select_related(
            "user__role"
        )

    def is_participant(self, user) -> bool:
        return self.participations.filter(user=user, left_on__isnull=True).exists()

    def archive(self, by=None) -> None:
        """FR-019: records are kept; the project only leaves the active lists."""
        self.status = ProjectStatus.ARCHIVED
        self.archived_at = timezone.now()
        self.updated_by = by
        self.save(update_fields=["status", "archived_at", "updated_by", "updated_at"])

    def set_status(self, status, by=None) -> None:
        if status == ProjectStatus.ARCHIVED:
            self.archive(by=by)
            return
        self.status = status
        self.archived_at = None
        self.updated_by = by
        self.save(update_fields=["status", "archived_at", "updated_by", "updated_at"])

    def progress(self) -> int:
        """FR-018: weighted average of the validated progress of top-level tasks."""
        from django.apps import apps  # noqa: PLC0415

        if not apps.is_installed("internship_management.tasks"):
            return 0
        from internship_management.tasks.models import project_progress  # noqa: PLC0415

        return project_progress(self)


class ProjectDepartment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(Project, on_delete=models.CASCADE)
    department = models.ForeignKey("organization.Department", on_delete=models.PROTECT)

    class Meta:
        db_table = "project_departments"
        constraints = [
            models.UniqueConstraint(
                fields=["project", "department"],
                name="project_departments_pair",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.project} - {self.department}"


class Participation(BaseModel):
    """FR-016: an employee or intern taking part in a project."""

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="participations",
        verbose_name=_("project"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="participations",
        verbose_name=_("user"),
    )
    project_role = models.CharField(
        _("project role"),
        max_length=20,
        choices=ProjectRole.choices,
        default=ProjectRole.MEMBER,
    )
    joined_on = models.DateField(_("joined on"), default=timezone.localdate)
    left_on = models.DateField(_("left on"), null=True, blank=True)

    class Meta(BaseModel.Meta):
        db_table = "project_participants"
        verbose_name = _("participation")
        verbose_name_plural = _("participations")
        constraints = [
            models.UniqueConstraint(
                fields=["project", "user"],
                condition=Q(left_on__isnull=True, is_deleted=False),
                name="project_participants_one_open",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} - {self.project}"

    def leave(self, by=None) -> None:
        self.left_on = timezone.localdate()
        self.updated_by = by
        self.save(update_fields=["left_on", "updated_by", "updated_at"])
